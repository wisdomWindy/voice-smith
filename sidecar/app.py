"""VoiceSmith local engine sidecar.

M0/M1: FastAPI shell with health, doctor, voices, mock preview and mock
async synthesis. The real GPT-SoVITS inference/training adapter lands in M2.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import math
import os
import queue
import re
import shutil
import signal
import sqlite3
import struct
import subprocess
import sys
import threading
import time
import uuid
import wave
import zipfile
from contextlib import closing
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent))

import assets as asset_store
import asset_install
import asr as asr_engine
import dataset as dataset_qc
import engine_paths
import slice as slice_engine
import tasks as task_queue
import training as training_runner
import uvr5 as uvr5_engine
from real_engine import RealEngine

APP_VERSION = "0.2.8"
TOKEN = ""
DATA_DIR = Path.cwd() / ".data"
DB_PATH = DATA_DIR / "voice_smith.db"
OUTPUT_DIR = DATA_DIR / "outputs"
MODEL_DIR = DATA_DIR / "models"
LOCK = threading.Lock()
STOP_EVENT = threading.Event()
REAL_ENGINE: Optional[RealEngine] = None
REAL_ENGINE_LOCK = threading.Lock()
SYNTH_QUEUE: "queue.Queue[str]" = queue.Queue()
SYNTH_WORKER: Optional[threading.Thread] = None
SYNTH_WORKER_LOCK = threading.Lock()

app = FastAPI(title="VoiceSmith Engine", version=APP_VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:1420",
        "http://127.0.0.1:1420",
        "http://tauri.localhost",
        "https://tauri.localhost",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def project_root(project_path: Optional[str]) -> Optional[Path]:
    """Validate a project folder under <install>/projects and return it."""
    if not project_path:
        return None
    root = (DATA_DIR.parent / "projects").resolve()
    target = Path(project_path).expanduser().resolve()
    if target == root or root not in target.parents:
        return None
    if not target.is_dir():
        return None
    return target


def models_root() -> Path:
    root = DATA_DIR.parent / "models"
    root.mkdir(parents=True, exist_ok=True)
    return root


def safe_name(raw: str, fallback: str = "dataset") -> str:
    text = "".join(ch for ch in str(raw).strip() if ch not in '<>:"/\\|?*' and ch.isprintable())
    text = text.strip().strip(".")[:60]
    return text or fallback


def migrate_model_store() -> None:
    """Move legacy training experiments from data/training into <install>/models."""
    source = DATA_DIR / "training" / "experiments"
    dest = models_root()
    if source.is_dir():
        for child in list(source.iterdir()):
            target = dest / child.name
            if target.exists():
                continue
            try:
                shutil.move(str(child), str(target))
            except Exception:  # noqa: BLE001
                continue
    prefix = str(source)
    new_prefix = str(dest)
    with LOCK, closing(connect()) as conn:
        for table, fields in (
            ("trainings", ("output_dir", "s1_model", "s2_model")),
            ("voices", ("s1_model", "s2_model")),
        ):
            rows = conn.execute(f"SELECT id,{','.join(fields)} FROM {table}").fetchall()
            for row in rows:
                updates = {}
                for field in fields:
                    value = row[field]
                    if value and str(value).startswith(prefix):
                        updates[field] = str(value).replace(prefix, new_prefix, 1)
                if updates:
                    sets = ", ".join(f"{key} = ?" for key in updates)
                    conn.execute(f"UPDATE {table} SET {sets} WHERE id = ?", (*updates.values(), row["id"]))
        conn.commit()


def recover_stale_trainings() -> None:
    """A sidecar restart means no training runner survived; make rows resumable."""
    with LOCK, closing(connect()) as conn:
        conn.execute(
            "UPDATE trainings SET status = 'cancelled', stage = 'cancelled', "
            "detail = '已停止，可继续', finished_at = ? "
            "WHERE status IN ('queued', 'running', 'cancelling')",
            (now_iso(),),
        )
        conn.commit()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def require_token(authorization: Optional[str] = Header(default=None)) -> None:
    if not TOKEN:
        return
    if authorization != f"Bearer {TOKEN}":
        raise HTTPException(status_code=401, detail="invalid engine token")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def builtin_voices_dir() -> Optional[Path]:
    candidates = [Path(__file__).resolve().parent / "builtin_voices"]
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        candidates.append(Path(bundle) / "builtin_voices")
    for candidate in candidates:
        if (candidate / "manifest.json").is_file():
            return candidate
    return None


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    with LOCK, closing(connect()) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS voices (
              id TEXT PRIMARY KEY,
              name TEXT NOT NULL,
              type TEXT NOT NULL,
              status TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS jobs (
              id TEXT PRIMARY KEY,
              request_id TEXT UNIQUE,
              text TEXT NOT NULL,
              voice_id TEXT NOT NULL,
              params_json TEXT NOT NULL,
              status TEXT NOT NULL,
              progress INTEGER NOT NULL DEFAULT 0,
              audio_path TEXT,
              error TEXT,
              batch_id TEXT,
              created_at TEXT NOT NULL,
              finished_at TEXT
            );
            CREATE TABLE IF NOT EXISTS settings (
              key TEXT PRIMARY KEY,
              value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS trainings (
              id TEXT PRIMARY KEY,
              request_id TEXT UNIQUE,
              exp_name TEXT NOT NULL,
              dataset_list TEXT NOT NULL,
              status TEXT NOT NULL,
              stage TEXT NOT NULL DEFAULT 'queued',
              phase TEXT NOT NULL DEFAULT '',
              progress INTEGER NOT NULL DEFAULT 0,
              detail TEXT NOT NULL DEFAULT '',
              log_path TEXT,
              output_dir TEXT,
              s1_model TEXT,
              s2_model TEXT,
              spec_json TEXT NOT NULL DEFAULT '{}',
              created_at TEXT NOT NULL,
              finished_at TEXT
            );
            CREATE TABLE IF NOT EXISTS emotions (
              id TEXT PRIMARY KEY,
              voice_id TEXT NOT NULL,
              name TEXT NOT NULL,
              ref_audio_path TEXT NOT NULL,
              ref_text TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks (
              id TEXT PRIMARY KEY,
              kind TEXT NOT NULL,
              title TEXT NOT NULL,
              status TEXT NOT NULL,
              stage TEXT NOT NULL DEFAULT '',
              progress REAL NOT NULL DEFAULT 0,
              detail TEXT NOT NULL DEFAULT '',
              payload_json TEXT NOT NULL DEFAULT '{}',
              result_json TEXT NOT NULL DEFAULT '{}',
              created_at TEXT NOT NULL,
              started_at TEXT,
              finished_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(created_at DESC);
            """
        )
        existing = {row[1] for row in conn.execute("PRAGMA table_info(voices)").fetchall()}
        for column, ddl in {
            "ref_audio_path": "TEXT",
            "ref_text": "TEXT",
            "prompt_lang": "TEXT DEFAULT 'zh'",
            "text_lang": "TEXT DEFAULT 'zh'",
            "model_version": "TEXT DEFAULT 'v4'",
            "engine": "TEXT DEFAULT 'mock'",
            "s1_model": "TEXT",
            "s2_model": "TEXT",
        }.items():
            if column not in existing:
                conn.execute(f"ALTER TABLE voices ADD COLUMN {column} {ddl}")
        existing_jobs = {row[1] for row in conn.execute("PRAGMA table_info(jobs)").fetchall()}
        if "batch_id" not in existing_jobs:
            conn.execute("ALTER TABLE jobs ADD COLUMN batch_id TEXT")
        existing_trainings = {row[1] for row in conn.execute("PRAGMA table_info(trainings)").fetchall()}
        if "phase" not in existing_trainings:
            conn.execute("ALTER TABLE trainings ADD COLUMN phase TEXT NOT NULL DEFAULT ''" )
        if "spec_json" not in existing_trainings:
            conn.execute("ALTER TABLE trainings ADD COLUMN spec_json TEXT NOT NULL DEFAULT '{}'")
        conn.execute(
            "INSERT OR IGNORE INTO voices(id,name,type,status,created_at) VALUES(?,?,?,?,?)",
            ("demo_edge", "示例音色（Mock）", "free", "ready", now_iso()),
        )
        conn.execute(
            "UPDATE trainings SET status='failed', detail='engine restarted', finished_at=? "
            "WHERE status IN ('queued','running','cancelling')",
            (now_iso(),),
        )
        sample = DATA_DIR / "sample" / "ref_hui.wav"
        if sample.exists():
            ref_dir = DATA_DIR / "voices" / "demo_hui"
            ref_dir.mkdir(parents=True, exist_ok=True)
            ref_file = ref_dir / "ref.wav"
            if not ref_file.exists():
                shutil.copy2(sample, ref_file)
            conn.execute(
                """
                INSERT OR IGNORE INTO voices(
                  id,name,type,status,created_at,ref_audio_path,ref_text,prompt_lang,text_lang,model_version,engine
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    "demo_hui",
                    "示例音色（Huihui 参考）",
                    "quick",
                    "ready",
                    now_iso(),
                    str(ref_file),
                    "先帝创业未半而中道崩殂，今天下三分，益州疲弊，此诚危急存亡之秋也。",
                    "zh",
                    "zh",
                    "v4",
                    "gpt-sovits",
                ),
            )
            conn.execute("UPDATE voices SET model_version='v4' WHERE id='demo_hui'")
        builtin = builtin_voices_dir()
        if builtin:
            manifest = json.loads((builtin / "manifest.json").read_text(encoding="utf-8"))
            for item in manifest.get("voices", []):
                source = builtin / str(item["file"])
                if not source.is_file():
                    continue
                ref_dir = DATA_DIR / "voices" / str(item["id"])
                ref_dir.mkdir(parents=True, exist_ok=True)
                ref_file = ref_dir / "ref.wav"
                shutil.copy2(source, ref_file)
                conn.execute(
                    """
                    INSERT INTO voices(
                      id,name,type,status,created_at,ref_audio_path,ref_text,prompt_lang,text_lang,model_version,engine
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(id) DO UPDATE SET
                      name=excluded.name,
                      ref_audio_path=excluded.ref_audio_path,
                      ref_text=excluded.ref_text,
                      status='ready'
                    """,
                    (
                        str(item["id"]),
                        str(item["name"]),
                        "quick",
                        "ready",
                        now_iso(),
                        str(ref_file),
                        str(item["ref_text"]),
                        str(item.get("prompt_lang") or "zh"),
                        str(item.get("text_lang") or "zh"),
                        "v4",
                        "gpt-sovits",
                    ),
                )
        conn.commit()


def get_setting(key: str, default: str = "") -> str:
    with LOCK, closing(connect()) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else default


def set_setting(key: str, value: str) -> None:
    with LOCK, closing(connect()) as conn:
        conn.execute(
            "INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        conn.commit()


def get_voice(voice_id: str) -> Optional[dict[str, Any]]:
    with LOCK, closing(connect()) as conn:
        row = conn.execute("SELECT * FROM voices WHERE id = ?", (voice_id,)).fetchone()
        return dict(row) if row else None


def voice_available(voice: dict[str, Any]) -> bool:
    if voice.get("type") != "trained":
        return True
    s1 = voice.get("s1_model")
    s2 = voice.get("s2_model")
    return bool(s1 and s2 and Path(str(s1)).is_file() and Path(str(s2)).is_file())


def list_voices() -> list[dict[str, Any]]:
    with LOCK, closing(connect()) as conn:
        rows = conn.execute("SELECT * FROM voices ORDER BY created_at ASC").fetchall()
        items = [dict(r) for r in rows]
    for item in items:
        item["available"] = voice_available(item)
    return items


def delete_voice(voice_id: str) -> bool:
    voice = get_voice(voice_id)
    if not voice:
        return False
    with LOCK, closing(connect()) as conn:
        conn.execute("DELETE FROM voices WHERE id = ?", (voice_id,))
        conn.commit()
    target = DATA_DIR / "voices" / voice_id
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)
    return True


def list_emotions(voice_id: str) -> list[dict[str, Any]]:
    with LOCK, closing(connect()) as conn:
        rows = conn.execute(
            "SELECT * FROM emotions WHERE voice_id = ? ORDER BY created_at ASC", (voice_id,)
        ).fetchall()
        return [dict(row) for row in rows]


def get_emotion(emotion_id: Optional[str]) -> Optional[dict[str, Any]]:
    if not emotion_id:
        return None
    with LOCK, closing(connect()) as conn:
        row = conn.execute("SELECT * FROM emotions WHERE id = ?", (emotion_id,)).fetchone()
        return dict(row) if row else None


def create_emotion(voice_id: str, name: str, ref_audio_path: str, ref_text: str) -> dict[str, Any]:
    if not get_voice(voice_id):
        raise FileNotFoundError("voice not found")
    source = Path(ref_audio_path).expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(str(source))
    emotion_id = f"emo_{uuid.uuid4().hex[:12]}"
    target_dir = DATA_DIR / "voices" / voice_id / "emotions"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{emotion_id}{source.suffix or '.wav'}"
    shutil.copy2(source, target)
    with LOCK, closing(connect()) as conn:
        conn.execute(
            "INSERT INTO emotions(id,voice_id,name,ref_audio_path,ref_text,created_at) VALUES(?,?,?,?,?,?)",
            (emotion_id, voice_id, name, str(target), ref_text, now_iso()),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM emotions WHERE id = ?", (emotion_id,)).fetchone()
        return dict(row)


def delete_emotion(emotion_id: str) -> bool:
    emotion = get_emotion(emotion_id)
    if not emotion:
        return False
    with LOCK, closing(connect()) as conn:
        conn.execute("DELETE FROM emotions WHERE id = ?", (emotion_id,))
        conn.commit()
    path = Path(emotion["ref_audio_path"])
    if path.exists():
        path.unlink(missing_ok=True)
    return True


def _reference_score(audio_path: str, duration: float) -> Optional[float]:
    """Score a training slice for use as the inference prompt."""
    try:
        import numpy as np
        import soundfile as sf

        data, _ = sf.read(audio_path, dtype="float32", always_2d=False)
    except Exception:  # noqa: BLE001
        return None
    if getattr(data, "ndim", 1) > 1:
        data = data.mean(axis=1)
    if data.size == 0:
        return None
    peak = float(np.max(np.abs(data)))
    rms = float(np.sqrt(np.mean(data * data)))
    if rms < 0.01:
        return None
    silence = float(np.mean(np.abs(data) < 0.006))
    clipping = float(np.mean(np.abs(data) > 0.995))
    duration_score = max(0.0, min(1.0, 1.0 - abs(duration - 7.0) / 4.0))
    rms_score = max(0.0, min(1.0, rms / 0.05))
    if rms > 0.18:
        rms_score *= max(0.2, 1.0 - (rms - 0.18) * 4)
    silence_score = max(0.0, 1.0 - silence * 2.0)
    clip_score = max(0.0, 1.0 - clipping * 20.0)
    return (
        duration_score * 0.35
        + rms_score * 0.25
        + silence_score * 0.25
        + clip_score * 0.15
        + (0.05 if peak < 0.99 else 0.0)
    )


def register_trained_voice(
    training_id: str,
    record: dict[str, Any],
    s1_model: Optional[str],
    s2_model: Optional[str],
) -> Optional[str]:
    if not s1_model or not s2_model:
        return None
    list_path = Path(str(record.get("dataset_list") or ""))
    if not list_path.exists():
        return None
    sample_audio = ""
    sample_text = ""
    best: Optional[tuple[float, str, str]] = None
    for raw in list_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|", 3)
        if len(parts) != 4:
            continue
        audio_path, text = parts[0].strip(), parts[3].strip()
        if not audio_path or not Path(audio_path).exists() or not text:
            continue
        try:
            import soundfile as sf

            duration = float(sf.info(audio_path).duration)
        except Exception:  # noqa: BLE001
            duration = 0.0
        if duration < 3.0 or duration > 12.0:
            continue
        score = _reference_score(audio_path, duration)
        if score is None:
            continue
        if best is None or score > best[0]:
            best = (score, audio_path, text)
    if best is not None:
        sample_audio, sample_text = best[1], best[2]
    if not sample_audio or not Path(sample_audio).exists() or not sample_text:
        return None
    voice_id = f"trained_{training_id[-6:]}"
    ref_dir = DATA_DIR / "voices" / voice_id
    ref_dir.mkdir(parents=True, exist_ok=True)
    ref_file = ref_dir / "ref.wav"
    if not ref_file.exists():
        shutil.copy2(sample_audio, ref_file)
    with LOCK, closing(connect()) as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO voices(
              id,name,type,status,created_at,ref_audio_path,ref_text,prompt_lang,text_lang,model_version,engine,s1_model,s2_model
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                voice_id,
                f"{record.get('exp_name') or '微调'}（微调）",
                "trained",
                "ready",
                now_iso(),
                str(ref_file),
                sample_text,
                "zh",
                "zh",
                "v4",
                "gpt-sovits",
                s1_model,
                s2_model,
            ),
        )
        conn.execute(
            "UPDATE voices SET s1_model=?, s2_model=?, status='ready' WHERE id=?",
            (s1_model, s2_model, voice_id),
        )
        conn.commit()
    return voice_id


def real_ready() -> bool:
    if not asset_store.list_assets().get("ready"):
        return False
    try:
        import torch  # noqa: F401
        return True
    except Exception:
        return False


def get_real_engine() -> RealEngine:
    global REAL_ENGINE
    with REAL_ENGINE_LOCK:
        if REAL_ENGINE is None:
            REAL_ENGINE = RealEngine(
                asset_store.ENGINE_ROOT, DATA_DIR / "logs" / "engine.log", DATA_DIR
            )
        return REAL_ENGINE


def run_real_job(job_id: str, text: str, voice: dict[str, Any], params: dict[str, Any]) -> None:
    emotion = get_emotion(str(params.get("emotion_id") or ""))
    ref = emotion["ref_audio_path"] if emotion else voice.get("ref_audio_path")
    ref_text = emotion["ref_text"] if emotion else voice.get("ref_text")
    if not ref or not Path(ref).exists() or not ref_text:
        update_job(job_id, status="failed", error="voice has no reference audio", finished_at=now_iso())
        return
    project = project_root(str(params.get("project_path") or ""))
    out = (project / "outputs" / f"{job_id}.wav") if project is not None else (OUTPUT_DIR / f"{job_id}.wav")
    out.parent.mkdir(parents=True, exist_ok=True)
    log_path = DATA_DIR / "logs" / "engine.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    update_job(job_id, status="running", progress=10)
    request = {
        "id": job_id,
        "text": text,
        "ref": str(ref),
        "ref_text": ref_text,
        "out": str(out),
        "text_lang": str(voice.get("text_lang") or "zh"),
        "prompt_lang": str(voice.get("prompt_lang") or "zh"),
        "speed": params.get("speed", 1.0),
        "sample_steps": max(1, min(int(params.get("sample_steps") or 32), 64)),
        "text_split_method": str(params.get("text_split_method") or "cut1"),
        "seed": params.get("seed", -1),
        "s1_model": voice.get("s1_model"),
        "s2_model": voice.get("s2_model"),
        "model_version": voice.get("model_version") or "v4",
    }
    try:
        response = get_real_engine().synthesize(request)
        current = get_job(job_id)
        if not current or current["status"] == "cancelled":
            return
        if not out.exists():
            update_job(job_id, status="failed", error="engine returned no audio", finished_at=now_iso())
            return
        update_job(job_id, status="succeeded", progress=100, audio_path=str(out), finished_at=now_iso())
    except Exception as exc:  # noqa: BLE001
        update_job(job_id, status="failed", error=str(exc)[-2000:], finished_at=now_iso())


def job_row(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    if item.get("audio_path"):
        item["audio_url"] = f"/api/v1/syntheses/{item['id']}/audio"
    else:
        item["audio_url"] = None
    return item


def get_job(job_id: str) -> Optional[dict[str, Any]]:
    with LOCK, closing(connect()) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return job_row(row) if row else None


def list_jobs(limit: int = 50) -> list[dict[str, Any]]:
    with LOCK, closing(connect()) as conn:
        rows = conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [job_row(r) for r in rows]


def create_job(
    text: str,
    voice_id: str,
    params: dict[str, Any],
    request_id: Optional[str],
    batch_id: Optional[str] = None,
) -> dict[str, Any]:
    job_id = f"job_{uuid.uuid4().hex[:12]}"
    with LOCK, closing(connect()) as conn:
        if request_id:
            row = conn.execute("SELECT * FROM jobs WHERE request_id = ?", (request_id,)).fetchone()
            if row:
                return job_row(row)
        conn.execute(
            """
            INSERT INTO jobs(id, request_id, text, voice_id, params_json, status, progress, batch_id, created_at)
            VALUES(?,?,?,?,?,?,?,?,?)
            """,
            (
                job_id,
                request_id,
                text,
                voice_id,
                json.dumps(params, ensure_ascii=False),
                "queued",
                0,
                batch_id,
                now_iso(),
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return job_row(row)


def update_job(job_id: str, **fields: Any) -> None:
    allowed = {"status", "progress", "audio_path", "error", "finished_at"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    sets = ", ".join(f"{k} = ?" for k in updates)
    with LOCK, closing(connect()) as conn:
        conn.execute(f"UPDATE jobs SET {sets} WHERE id = ?", (*updates.values(), job_id))
        conn.commit()


def make_wav(duration: float = 1.0, sample_rate: int = 32000, freq: float = 440.0) -> bytes:
    frames = max(1, int(duration * sample_rate))
    fade = max(1, int(sample_rate * 0.03))
    buf = BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        for i in range(frames):
            env = min(1.0, i / fade, (frames - i) / fade)
            value = int(0.16 * 32767 * env * math.sin(2 * math.pi * freq * i / sample_rate))
            wf.writeframes(struct.pack("<h", max(-32768, min(32767, value))))
    return buf.getvalue()


def run_mock_job(job_id: str, text: str) -> None:
    steps = max(4, min(10, len(text) // 80 + 4))
    for step in range(1, steps + 1):
        if STOP_EVENT.is_set():
            return
        current = get_job(job_id)
        if not current or current["status"] == "cancelled":
            return
        time.sleep(0.25)
        update_job(job_id, status="running", progress=int(step / steps * 92))
    current = get_job(job_id)
    if not current or current["status"] == "cancelled":
        return
    duration = max(0.8, min(8.0, len(text) * 0.04))
    path = OUTPUT_DIR / f"{job_id}.wav"
    path.write_bytes(make_wav(duration=duration, freq=392.0))
    update_job(
        job_id,
        status="succeeded",
        progress=100,
        audio_path=str(path),
        finished_at=now_iso(),
    )


def _synthesis_worker() -> None:
    while not STOP_EVENT.is_set():
        try:
            job_id = SYNTH_QUEUE.get(timeout=0.5)
        except queue.Empty:
            continue
        if job_id is None:
            return
        job = get_job(job_id)
        if not job or job["status"] != "queued":
            continue
        try:
            params = json.loads(job.get("params_json") or "{}")
        except json.JSONDecodeError:
            params = {}
        voice = get_voice(job["voice_id"])
        if not voice:
            update_job(job_id, status="failed", error="voice not found", finished_at=now_iso())
            continue
        try:
            if real_ready() and voice.get("ref_audio_path"):
                run_real_job(job_id, job["text"], voice, params)
            else:
                run_mock_job(job_id, job["text"])
        except Exception as exc:  # noqa: BLE001
            update_job(job_id, status="failed", error=str(exc)[-2000:], finished_at=now_iso())


def _ensure_synthesis_worker() -> None:
    global SYNTH_WORKER
    with SYNTH_WORKER_LOCK:
        if SYNTH_WORKER is not None and SYNTH_WORKER.is_alive():
            return
        # A restart kills the in-flight engine call; queued jobs are re-queued.
        with LOCK, closing(connect()) as conn:
            conn.execute(
                "UPDATE jobs SET status='failed', error='engine restarted', finished_at=? "
                "WHERE status='running'",
                (now_iso(),),
            )
            rows = conn.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY created_at").fetchall()
            conn.commit()
        for row in rows:
            SYNTH_QUEUE.put(row["id"])
        SYNTH_WORKER = threading.Thread(target=_synthesis_worker, name="synthesis-queue", daemon=True)
        SYNTH_WORKER.start()


def enqueue_synthesis(job_id: str) -> None:
    _ensure_synthesis_worker()
    SYNTH_QUEUE.put(job_id)


class PreviewRequest(BaseModel):
    text: str = Field(min_length=1, max_length=10000)
    voice_id: str = "demo_edge"
    params: dict[str, Any] = Field(default_factory=dict)


class SynthesisRequest(BaseModel):
    text: str = Field(min_length=1, max_length=10000)
    voice_id: str = "demo_edge"
    params: dict[str, Any] = Field(default_factory=dict)
    request_id: Optional[str] = None
    project_path: Optional[str] = None


class BatchSynthesisRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=50)
    voice_id: str = "demo_edge"
    params: dict[str, Any] = Field(default_factory=dict)
    request_id: Optional[str] = None
    project_path: Optional[str] = None


class EmotionRequest(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    ref_audio_path: str
    ref_text: str = Field(min_length=1, max_length=500)


class DatasetQCRequest(BaseModel):
    dataset_list: str


class ASRRequest(BaseModel):
    audio_path: str
    language: str = "zh"


class ASRFolderRequest(BaseModel):
    audio_dir: str
    language: str = "zh"
    speaker: str = "speaker"


class UVR5Request(BaseModel):
    audio_path: str


class SliceRequest(BaseModel):
    audio_path: str
    min_sec: float = 5.0
    max_sec: float = 15.0


class DatasetPreprocessRequest(BaseModel):
    audio_paths: list[str] = Field(min_length=1, max_length=500)
    language: str = "zh"
    speaker: str = "speaker"
    min_sec: float = 3.0
    separate: bool = True
    dereverb: bool = True
    deecho_agg: int = Field(default=0, ge=0, le=20)


class AssetInstallRequest(BaseModel):
    url: str = ""
    sha256: str = ""


class TrainingRequest(BaseModel):
    dataset_list: str
    exp_name: str = Field(default="my_voice", min_length=1, max_length=40)
    s1_epochs: int = Field(default=15, ge=1, le=100000)
    s2_epochs: int = Field(default=4, ge=1, le=100000)
    lora_rank: int = Field(default=32, ge=1, le=256)
    batch_size: int = Field(default=2, ge=1, le=8)
    num_workers: int = Field(default=2, ge=1, le=8)
    force: bool = False
    request_id: Optional[str] = None
    project_path: Optional[str] = None


class DoctorCheck(BaseModel):
    id: str
    name: str
    status: str
    detail: str
    fix: str = ""


@app.get("/health")
def health() -> dict[str, Any]:
    assets_ready = bool(asset_store.list_assets().get("ready"))
    engine_ready = real_ready()
    return {
        "status": "ok",
        "version": APP_VERSION,
        "engine": "gpt-sovits" if engine_ready else "mock",
        "model": "v4" if engine_ready else "none",
        "mock": not engine_ready,
        "assets_ready": assets_ready,
        "python": sys.version.split()[0],
        "data_dir": str(DATA_DIR),
        "engine_source": str(asset_store.ENGINE_ROOT),
        "assets_root": str(asset_store.ASSETS_ROOT),
    }


@app.get("/api/v1/terms")
def terms() -> dict[str, Any]:
    return {"accepted": get_setting("terms_accepted") == "1"}


@app.post("/api/v1/terms/accept")
def terms_accept() -> dict[str, Any]:
    set_setting("terms_accepted", "1")
    return {"ok": True, "accepted": True}


@app.get("/api/v1/diagnostics", dependencies=[Depends(require_token)])
def diagnostics() -> Response:
    payload = {
        "version": APP_VERSION,
        "health": health(),
        "doctor": doctor(),
        "assets": asset_store.list_assets(),
        "python": sys.version,
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("diagnostics.json", json.dumps(payload, ensure_ascii=False, indent=2))
        for name in ("sidecar.log", "engine.log"):
            path = DATA_DIR / "logs" / name
            if path.exists():
                archive.writestr(name, path.read_text(encoding="utf-8", errors="replace")[-20000:])
    buffer.seek(0)
    return Response(
        buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="voicesmith-diagnostics.zip"'},
    )


@app.post("/api/v1/doctor/run", dependencies=[Depends(require_token)])
def doctor() -> dict[str, Any]:
    checks: list[dict[str, str]] = []

    py = sys.version_info
    py_ok = (3, 10) <= (py.major, py.minor) <= (3, 12)
    checks.append({
        "id": "python", "name": "Python 版本",
        "status": "pass" if py_ok else "warn",
        "detail": f"{py.major}.{py.minor}.{py.micro}",
        "fix": "" if py_ok else "GPT-SoVITS 推荐 Python 3.10–3.12；请切换 sidecar 运行时",
    })

    torch_ok = False
    try:
        import torch  # type: ignore
        torch_ok = True
        checks.append({
            "id": "torch", "name": "PyTorch",
            "status": "pass", "detail": torch.__version__,
            "fix": "",
        })
        cuda_ok = bool(torch.cuda.is_available())
        checks.append({
            "id": "cuda", "name": "CUDA",
            "status": "pass" if cuda_ok else "fail",
            "detail": torch.version.cuda or "not available",
            "fix": "" if cuda_ok else "妫€鏌?NVIDIA 驱动/CUDA wheel",
        })
    except Exception as exc:  # noqa: BLE001
        checks.append({
            "id": "torch", "name": "PyTorch",
            "status": "fail", "detail": str(exc),
            "fix": "安装与 CUDA 匹配的 torch/torchaudio",
        })
        checks.append({
            "id": "cuda", "name": "CUDA",
            "status": "fail", "detail": "torch 未安装，无法检测",
            "fix": "先安装 torch",
        })

    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=5,
        )
        detail = out.stdout.strip().splitlines()[0] if out.stdout.strip() else "no GPU"
        checks.append({
            "id": "gpu", "name": "GPU",
            "status": "pass" if out.returncode == 0 else "fail",
            "detail": detail,
            "fix": "" if out.returncode == 0 else "安装/更新 NVIDIA 驱动",
        })
    except Exception as exc:  # noqa: BLE001
        checks.append({
            "id": "gpu", "name": "GPU",
            "status": "fail", "detail": str(exc),
            "fix": "安装 NVIDIA 椹卞姩骞剁‘淇?nvidia-smi 可用",
        })

    ffmpeg = str(engine_paths.ffmpeg_path() or "")
    checks.append({
        "id": "ffmpeg", "name": "ffmpeg",
        "status": "pass" if ffmpeg else "fail",
        "detail": ffmpeg or "not found",
        "fix": "" if ffmpeg else "将 ffmpeg.exe/ffprobe.exe 放入资产目录 assets/bin 或 PATH",
    })

    try:
        free_gb = shutil.disk_usage(DATA_DIR).free / (1024 ** 3)
        checks.append({
            "id": "disk", "name": "磁盘空间",
            "status": "pass" if free_gb >= 20 else "warn",
            "detail": f"{free_gb:.1f} GB free",
            "fix": "" if free_gb >= 20 else "建议预留 20GB 以上",
        })
    except Exception as exc:  # noqa: BLE001
        checks.append({
            "id": "disk", "name": "磁盘空间",
            "status": "fail", "detail": str(exc), "fix": "检查数据目录权限",
        })

    asset_state = asset_store.list_assets()
    by_id = {item["id"]: item for item in asset_state["items"]}
    frontend_ids = ["bert", "hubert", "g2pw"]
    missing_frontend = [i for i in frontend_ids if not by_id.get(i, {}).get("present")]
    checks.append({
        "id": "text_frontend", "name": "文本前端（BERT/HuBERT/G2PW）",
        "status": "pass" if not missing_frontend else "warn",
        "detail": "已就绪" if not missing_frontend else "缺少：" + ", ".join(missing_frontend),
        "fix": "" if not missing_frontend else "在模型资产页导入/下载 BERT、HuBERT、G2PWModel",
    })
    weight_ids = ["gpt", "sovits", "vocoder", "sv"]
    missing_weights = [i for i in weight_ids if not by_id.get(i, {}).get("present")]
    checks.append({
        "id": "weights", "name": "GPT/SoVITS/SV 权重",
        "status": "pass" if not missing_weights else "warn",
        "detail": "已就绪" if not missing_weights else "缺少：" + ", ".join(missing_weights),
        "fix": "" if not missing_weights else "在模型资产页导入 s1v3/s2Gv4/vocoder.pth/SV 权重",
    })

    counts = {"pass": 0, "warn": 0, "fail": 0}
    for item in checks:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    return {"checks": checks, "summary": counts, "ok": counts["fail"] == 0}


@app.get("/api/v1/voices", dependencies=[Depends(require_token)])
def voices() -> dict[str, Any]:
    return {"items": list_voices()}


@app.delete("/api/v1/voices/{voice_id}", dependencies=[Depends(require_token)])
def voice_delete(voice_id: str) -> dict[str, Any]:
    if not delete_voice(voice_id):
        raise HTTPException(status_code=404, detail="voice not found")
    return {"ok": True, "voice_id": voice_id}


@app.get("/api/v1/voices/{voice_id}/emotions", dependencies=[Depends(require_token)])
def emotions(voice_id: str) -> dict[str, Any]:
    return {"items": list_emotions(voice_id)}


@app.post("/api/v1/voices/{voice_id}/emotions", status_code=201, dependencies=[Depends(require_token)])
def emotion_create(voice_id: str, req: EmotionRequest) -> dict[str, Any]:
    try:
        return create_emotion(voice_id, req.name, req.ref_audio_path, req.ref_text)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.delete("/api/v1/emotions/{emotion_id}", dependencies=[Depends(require_token)])
def emotion_delete(emotion_id: str) -> dict[str, Any]:
    if not delete_emotion(emotion_id):
        raise HTTPException(status_code=404, detail="emotion not found")
    return {"ok": True, "emotion_id": emotion_id}


def training_row(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["log_url"] = f"/api/v1/trainings/{item['id']}/log"
    return item


def get_training(training_id: str) -> Optional[dict[str, Any]]:
    with LOCK, closing(connect()) as conn:
        row = conn.execute("SELECT * FROM trainings WHERE id = ?", (training_id,)).fetchone()
        return training_row(row) if row else None


def list_trainings(limit: int = 30) -> list[dict[str, Any]]:
    with LOCK, closing(connect()) as conn:
        rows = conn.execute("SELECT * FROM trainings ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [training_row(r) for r in rows]


TRAINING_FIELDS = {
    "status",
    "stage",
    "phase",
    "progress",
    "detail",
    "log_path",
    "output_dir",
    "s1_model",
    "s2_model",
    "finished_at",
}


def update_training(training_id: str, **fields: Any) -> None:
    updates = {key: value for key, value in fields.items() if key in TRAINING_FIELDS}
    if not updates:
        return
    with LOCK, closing(connect()) as conn:
        columns = ", ".join(f"{key} = ?" for key in updates)
        conn.execute(f"UPDATE trainings SET {columns} WHERE id = ?", (*updates.values(), training_id))
        conn.commit()


def create_training_record(req: TrainingRequest, spec: dict[str, Any]) -> dict[str, Any]:
    training_id = f"train_{uuid.uuid4().hex[:12]}"
    project = project_root(req.project_path)
    log_dir = (project / "logs") if project is not None else (DATA_DIR / "training" / "logs")
    log_path = log_dir / f"{training_id}.log"
    spec["log_path"] = str(log_path)
    spec["project_path"] = req.project_path or ""
    with LOCK, closing(connect()) as conn:
        if req.request_id:
            row = conn.execute("SELECT * FROM trainings WHERE request_id = ?", (req.request_id,)).fetchone()
            if row:
                return training_row(row)
        conn.execute(
            """
            INSERT INTO trainings(id,request_id,exp_name,dataset_list,status,stage,progress,detail,log_path,spec_json,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                training_id,
                req.request_id,
                req.exp_name,
                req.dataset_list,
                "queued",
                "queued",
                0,
                "排队",
                str(log_path),
                json.dumps(spec, ensure_ascii=False),
                now_iso(),
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM trainings WHERE id = ?", (training_id,)).fetchone()
        return training_row(row)


def active_training() -> Optional[dict[str, Any]]:
    with LOCK, closing(connect()) as conn:
        row = conn.execute(
            "SELECT * FROM trainings WHERE status IN ('queued','running','cancelling') "
            "ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    return training_row(row) if row else None


def training_callback(training_id: str, **fields: Any) -> None:
    stage = str(fields.get("stage") or "")
    status = "running"
    if stage == "done":
        status = "succeeded"
    elif stage == "failed":
        status = "failed"
    elif stage == "cancelled":
        status = "cancelled"
    if status in {"succeeded", "failed", "cancelled"}:
        fields["finished_at"] = now_iso()
    fields["status"] = status
    update_training(training_id, **fields)
    if status in {"succeeded", "cancelled"}:
        record = get_training(training_id)
        if record and record.get("s1_model") and record.get("s2_model"):
            register_trained_voice(training_id, record, record.get("s1_model"), record.get("s2_model"))


@app.post("/api/v1/datasets/qc", dependencies=[Depends(require_token)])
def dataset_qc_run(req: DatasetQCRequest) -> dict[str, Any]:
    path = Path(req.dataset_list).expanduser().resolve()
    if not path.exists():
        raise HTTPException(status_code=404, detail="dataset list not found")
    return dataset_qc.analyze_dataset(path)


@app.post("/api/v1/asr", dependencies=[Depends(require_token)])
def asr_transcribe(req: ASRRequest) -> dict[str, Any]:
    path = Path(req.audio_path).expanduser().resolve()
    if not path.exists():
        raise HTTPException(status_code=404, detail="audio not found")
    try:
        return {"text": asr_engine.transcribe(path, req.language)}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"ASR failed: {exc}") from exc


@app.post("/api/v1/datasets/transcribe", dependencies=[Depends(require_token)])
def dataset_transcribe(req: ASRFolderRequest) -> dict[str, Any]:
    folder = Path(req.audio_dir).expanduser().resolve()
    if not folder.is_dir():
        raise HTTPException(status_code=404, detail="audio directory not found")
    try:
        return asr_engine.transcribe_folder(folder, req.language, req.speaker)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"ASR failed: {exc}") from exc


@app.post("/api/v1/uvr5", dependencies=[Depends(require_token)])
def uvr5_separate(req: UVR5Request) -> dict[str, Any]:
    path = Path(req.audio_path).expanduser().resolve()
    if not path.exists():
        raise HTTPException(status_code=404, detail="audio not found")
    try:
        return uvr5_engine.separate(path)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"UVR5 failed: {exc}") from exc


@app.post("/api/v1/datasets/slice", dependencies=[Depends(require_token)])
def dataset_slice(req: SliceRequest) -> dict[str, Any]:
    path = Path(req.audio_path).expanduser().resolve()
    if not path.exists():
        raise HTTPException(status_code=404, detail="audio not found")
    try:
        return slice_engine.slice_audio(path, DATA_DIR / "datasets" / "slices", req.min_sec, req.max_sec)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"slice failed: {exc}") from exc


def _preprocess_audio(
    audio_paths: list[str],
    language: str,
    speaker: str,
    min_sec: float,
    report: Callable[..., None],
    project_path: str = "",
    dataset_name: str = "",
    deecho_agg: int = 0,
    separate: bool = True,
    dereverb: bool = True,
) -> dict[str, Any]:
    project = project_root(project_path)
    dataset_dir: Optional[Path] = None
    if project is not None:
        dataset_dir = project / "datasets" / safe_name(dataset_name or "dataset")
        dataset_dir.mkdir(parents=True, exist_ok=True)
        combined = dataset_dir / "slices" / f"slice_{uuid.uuid4().hex[:10]}"
    else:
        combined = DATA_DIR / "datasets" / "slices" / f"slice_{uuid.uuid4().hex[:10]}"
    combined.mkdir(parents=True, exist_ok=True)
    skipped: list[str] = []
    total = max(1, len(audio_paths))
    for index, raw in enumerate(audio_paths):
        report(stage=f"人声分离 {index + 1}/{total}", progress=round(0.05 + (index / total) * 0.5, 3))
        source = Path(raw).expanduser().resolve()
        if not source.exists():
            skipped.append(f"{source.name}: not found")
            continue
        try:
            def chunk_progress(fraction: float, i: int = index) -> None:
                report(
                    stage=f"人声分离 {i + 1}/{total}",
                    progress=round(0.05 + ((i + max(0.0, min(1.0, fraction))) / total) * 0.5, 3),
                )

            vocal = uvr5_engine.separate(source, progress=chunk_progress, deecho_agg=deecho_agg, separate=separate, dereverb=dereverb)
            report(stage=f"切片 {index + 1}/{total}", progress=round(0.55 + (index / total) * 0.05, 3))
            sliced = slice_engine.slice_audio(
                Path(vocal["vocal_path"]),
                combined.parent,
                min_sec,
                15.0,
            )
            for item in sliced["items"]:
                src = Path(item["path"])
                shutil.copy2(src, combined / f"{index:03d}_{src.name}")
        except Exception as exc:  # noqa: BLE001
            skipped.append(f"{source.name}: {exc}")
    if not any(combined.iterdir()):
        raise RuntimeError("no usable vocals: " + "; ".join(skipped[:5]))
    report(stage="ASR 转写", progress=0.8)
    result = asr_engine.transcribe_folder(combined, language, speaker, out_dir=dataset_dir)
    report(stage="完成", progress=1.0)
    return {**result, "slices_dir": str(combined), "skipped": skipped}


@app.post("/api/v1/datasets/preprocess", dependencies=[Depends(require_token)])
def dataset_preprocess(req: DatasetPreprocessRequest) -> dict[str, Any]:
    """Blocking variant kept for scripts; the UI submits a background task."""
    return _preprocess_audio(
        req.audio_paths,
        req.language,
        req.speaker,
        req.min_sec,
        lambda **_: None,
        deecho_agg=req.deecho_agg,
        separate=req.separate,
        dereverb=req.dereverb,
    )


class TaskCreateRequest(BaseModel):
    kind: str
    title: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)


def preprocess_task(task_id: str, payload: dict[str, Any], report: Callable[..., None]) -> dict[str, Any]:
    audio_paths = [str(item) for item in (payload.get("audio_paths") or [])]
    if not audio_paths:
        raise ValueError("audio_paths is empty")
    return _preprocess_audio(
        audio_paths,
        str(payload.get("language") or "zh"),
        str(payload.get("speaker") or "speaker"),
        float(payload.get("min_sec") or 5.0),
        report,
        str(payload.get("project_path") or ""),
        str(payload.get("dataset_name") or ""),
        int(payload.get("deecho_agg") or 0),
        bool(payload.get("separate", True)),
        bool(payload.get("dereverb", True)),
    )


@app.post("/api/v1/tasks", status_code=202, dependencies=[Depends(require_token)])
def task_create(req: TaskCreateRequest) -> dict[str, Any]:
    if req.kind == "preprocess" and not (req.payload.get("audio_paths") or []):
        raise HTTPException(status_code=400, detail="audio_paths is empty")
    try:
        return task_queue.create(req.kind, req.title, req.payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/tasks", dependencies=[Depends(require_token)])
def task_list(limit: int = Query(default=50, ge=1, le=200), kind: str = "") -> dict[str, Any]:
    return {"items": task_queue.list_tasks(limit, kind)}


@app.get("/api/v1/tasks/{task_id}", dependencies=[Depends(require_token)])
def task_get(task_id: str) -> dict[str, Any]:
    row = task_queue.get(task_id)
    if not row:
        raise HTTPException(status_code=404, detail="task not found")
    return row


@app.post("/api/v1/tasks/{task_id}/cancel", dependencies=[Depends(require_token)])
def task_cancel(task_id: str) -> dict[str, Any]:
    try:
        return task_queue.cancel(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="task not found") from exc


@app.post("/api/v1/trainings", status_code=202, dependencies=[Depends(require_token)])
def training_create(req: TrainingRequest) -> dict[str, Any]:
    if not Path(req.dataset_list).expanduser().exists():
        raise HTTPException(status_code=404, detail="dataset list not found")
    active = active_training()
    if active:
        raise HTTPException(status_code=409, detail="已有训练在执行或排队，请先停止后再开始")
    if training_runner.any_running():
        raise HTTPException(status_code=409, detail="上一个训练进程仍在停止中，请稍后再试")
    spec = {
        "dataset_list": req.dataset_list,
        "exp_name": req.exp_name,
        "s1_epochs": req.s1_epochs,
        "s2_epochs": req.s2_epochs,
        "lora_rank": req.lora_rank,
        "batch_size": req.batch_size,
        "num_workers": req.num_workers,
        "force": req.force,
        "project_path": req.project_path or "",
    }
    record = create_training_record(req, spec)
    if record["status"] == "queued":
        threading.Thread(
            target=training_runner.run_training,
            args=(record["id"], spec, training_callback),
            daemon=True,
        ).start()
    return record


@app.get("/api/v1/trainings", dependencies=[Depends(require_token)])
def trainings() -> dict[str, Any]:
    return {"items": list_trainings()}


@app.get("/api/v1/models", dependencies=[Depends(require_token)])
def models() -> dict[str, Any]:
    root = models_root()
    items: list[dict[str, Any]] = []
    if root.exists():
        final_s2 = re.compile(r"^.+_e\d+_s\d+(?:_l\d+)?\.pth$")
        for exp_dir in sorted(root.iterdir()):
            if not exp_dir.is_dir():
                continue
            s2_dir = exp_dir / "logs_s2_v4"
            s1_dir = exp_dir / "logs_s1"
            if not s1_dir.is_dir() or not any(s1_dir.rglob("*.ckpt")):
                continue
            if not s2_dir.is_dir():
                continue
            candidates = [
                path
                for path in s2_dir.glob("*.pth")
                if final_s2.match(path.name)
            ]
            if not candidates:
                continue
            path = max(candidates, key=lambda item: item.stat().st_mtime)
            stat = path.stat()
            items.append(
                {
                    "id": path.relative_to(DATA_DIR.parent).as_posix(),
                    "name": path.name,
                    "experiment": exp_dir.name,
                    "kind": "s2-final",
                    "size": stat.st_size,
                    "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
                    "path": str(path),
                }
            )
    items.sort(key=lambda item: item["modified_at"], reverse=True)
    return {"items": items}


@app.delete("/api/v1/models", dependencies=[Depends(require_token)])
def model_delete(path: str = Query(..., min_length=1)) -> dict[str, Any]:
    root = models_root().resolve()
    target = (DATA_DIR.parent / path).resolve()
    if not target.is_relative_to(root) or target.suffix.lower() not in {".ckpt", ".pth"}:
        raise HTTPException(status_code=400, detail="invalid model path")
    if not target.exists():
        raise HTTPException(status_code=404, detail="model not found")
    target.unlink()
    return {"ok": True, "path": str(target)}


@app.get("/api/v1/trainings/{training_id}", dependencies=[Depends(require_token)])
def training_get(training_id: str) -> dict[str, Any]:
    record = get_training(training_id)
    if not record:
        raise HTTPException(status_code=404, detail="training not found")
    return record


@app.get("/api/v1/trainings/{training_id}/log", dependencies=[Depends(require_token)])
def training_log(training_id: str, limit: int = 12000) -> dict[str, Any]:
    record = get_training(training_id)
    if not record:
        raise HTTPException(status_code=404, detail="training not found")
    return {"training_id": training_id, "log": training_runner.log_tail(training_id, limit)}


@app.post("/api/v1/trainings/{training_id}/publish", dependencies=[Depends(require_token)])
def training_publish(training_id: str) -> dict[str, Any]:
    record = get_training(training_id)
    if not record:
        raise HTTPException(status_code=404, detail="training not found")
    if record["status"] != "succeeded":
        raise HTTPException(status_code=409, detail="training is not succeeded")
    voice_id = register_trained_voice(training_id, record, record.get("s1_model"), record.get("s2_model"))
    if not voice_id:
        raise HTTPException(status_code=409, detail="training has no usable model/ref audio")
    voice = get_voice(voice_id)
    return {"ok": True, "voice_id": voice_id, "voice": voice}


@app.post("/api/v1/trainings/{training_id}/cancel", dependencies=[Depends(require_token)])
def training_cancel(training_id: str) -> dict[str, Any]:
    record = get_training(training_id)
    if not record:
        raise HTTPException(status_code=404, detail="training not found")
    if record["status"] in {"succeeded", "failed", "cancelled"}:
        return record
    update_training(training_id, status="cancelling", detail="正在取消")
    training_runner.request_cancel(training_id)
    # Give the worker a moment to tear down the process tree so one click is
    # enough; force the terminal state if it is stuck between stages.
    for _ in range(50):
        time.sleep(0.1)
        current = get_training(training_id)
        if current and current["status"] in {"succeeded", "failed", "cancelled"}:
            return current
    update_training(training_id, status="cancelled", detail="已取消")
    return get_training(training_id) or record


@app.post("/api/v1/trainings/{training_id}/resume", status_code=202, dependencies=[Depends(require_token)])
def training_resume(training_id: str, stage: str = Query(default="")) -> dict[str, Any]:
    record = get_training(training_id)
    if not record:
        raise HTTPException(status_code=404, detail="training not found")
    if record["status"] not in {"failed", "cancelled"}:
        raise HTTPException(status_code=409, detail="只有已停止或失败的训练可以继续")
    if training_runner.is_running(training_id):
        raise HTTPException(status_code=409, detail="训练进程仍在停止中，请稍后再试")
    if training_runner.any_running():
        raise HTTPException(status_code=409, detail="上一个训练进程仍在停止中，请稍后再试")
    active = active_training()
    if active and active["id"] != training_id:
        raise HTTPException(status_code=409, detail="已有训练在执行或排队，请先停止")
    exp_dir = str(record.get("output_dir") or "")
    if not exp_dir or not Path(exp_dir).is_dir():
        raise HTTPException(status_code=409, detail="找不到上次训练的检查点，请重新开始")
    checkpoints = list((Path(exp_dir) / "logs_s1" / "ckpt").glob("*.ckpt")) + list(
        (Path(exp_dir) / "logs_s2_v4").glob("G_*.pth")
    ) + list((Path(exp_dir) / "logs_s2_v4_lora_32").glob("G_*.pth"))
    if not checkpoints:
        raise HTTPException(status_code=409, detail="没有可继续的检查点（训练可能还没保存进度）")
    try:
        spec = json.loads(record.get("spec_json") or "{}")
    except json.JSONDecodeError:
        spec = {}
    spec.setdefault("dataset_list", record["dataset_list"])
    spec.setdefault("exp_name", record["exp_name"])
    spec.setdefault("s1_epochs", 100000)
    spec.setdefault("s2_epochs", 100000)
    spec.setdefault("batch_size", 2)
    spec.setdefault("num_workers", 2)
    spec.setdefault("force", False)
    spec["exp_dir"] = exp_dir
    spec["resume"] = True
    update_training(training_id, status="queued", stage="queued", progress=0, detail="继续训练", finished_at=None)
    threading.Thread(
        target=training_runner.run_training,
        args=(training_id, spec, training_callback),
        daemon=True,
    ).start()
    return get_training(training_id) or record


@app.delete("/api/v1/tasks/{task_id}", dependencies=[Depends(require_token)])
def task_delete(task_id: str) -> dict[str, Any]:
    row = task_queue.get(task_id)
    if not row:
        raise HTTPException(status_code=404, detail="task not found")
    if row["status"] in {"queued", "running", "cancelling"}:
        raise HTTPException(status_code=409, detail="请先取消任务再删除")
    result = row.get("result") or {}
    root = (DATA_DIR / "datasets").resolve()
    removed: list[str] = []
    for key in ("slices_dir", "list_path"):
        raw = result.get(key)
        if not raw:
            continue
        target = Path(str(raw)).expanduser().resolve()
        if target == root or root not in target.parents:
            continue
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink(missing_ok=True)
        removed.append(str(target))
    task_queue.delete(task_id)
    return {"ok": True, "removed": removed}


@app.delete("/api/v1/trainings/{training_id}", dependencies=[Depends(require_token)])
def training_delete(training_id: str) -> dict[str, Any]:
    record = get_training(training_id)
    if not record:
        raise HTTPException(status_code=404, detail="training not found")
    if record["status"] in {"queued", "running", "cancelling"}:
        raise HTTPException(status_code=409, detail="请先停止训练再删除")
    exp_root = models_root().resolve()
    exp_dir_raw = str(record.get("output_dir") or "")
    if exp_dir_raw:
        target = Path(exp_dir_raw).expanduser().resolve()
        if target != exp_root and exp_root in target.parents and target.exists():
            shutil.rmtree(target, ignore_errors=True)
    log_raw = str(record.get("log_path") or "")
    if log_raw:
        Path(log_raw).unlink(missing_ok=True)
    voice_id = f"trained_{training_id[-6:]}"
    removed_voice = delete_voice(voice_id) if get_voice(voice_id) else False
    with LOCK, closing(connect()) as conn:
        conn.execute("DELETE FROM trainings WHERE id = ?", (training_id,))
        conn.commit()
    return {"ok": True, "voice_removed": removed_voice}


class DatasetFilesRequest(BaseModel):
    slices_dir: Optional[str] = None
    list_path: Optional[str] = None
    dataset_dir: Optional[str] = None


@app.post("/api/v1/datasets/delete-files", dependencies=[Depends(require_token)])
def dataset_delete_files(req: DatasetFilesRequest) -> dict[str, Any]:
    roots = [
        (DATA_DIR / "datasets").resolve(),
        (DATA_DIR.parent / "projects").resolve(),
    ]
    removed: list[str] = []
    for raw in (req.slices_dir, req.list_path, req.dataset_dir):
        if not raw:
            continue
        target = Path(str(raw)).expanduser().resolve()
        if not any(target == root or root in target.parents for root in roots):
            continue
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink(missing_ok=True)
        removed.append(str(target))
    return {"ok": True, "removed": removed}


class AssetImportRequest(BaseModel):
    asset_id: str
    source_path: str


@app.get("/api/v1/assets", dependencies=[Depends(require_token)])
def assets() -> dict[str, Any]:
    return asset_store.list_assets()


@app.post("/api/v1/assets/verify", dependencies=[Depends(require_token)])
def assets_verify() -> dict[str, Any]:
    return asset_store.verify_assets()


@app.post("/api/v1/assets/import", dependencies=[Depends(require_token)])
def assets_import(req: AssetImportRequest) -> dict[str, Any]:
    try:
        return asset_store.import_asset(req.asset_id, req.source_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"source not found: {exc}") from exc
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/assets/asset-pack", dependencies=[Depends(require_token)])
def asset_pack_status() -> dict[str, Any]:
    return asset_install.status()


@app.post("/api/v1/assets/asset-pack/install", status_code=202, dependencies=[Depends(require_token)])
def asset_pack_install(req: AssetInstallRequest) -> dict[str, Any]:
    return asset_install.start(req.url, req.sha256)


@app.post("/api/v1/previews", dependencies=[Depends(require_token)])
def preview(req: PreviewRequest) -> Response:
    voice = get_voice(req.voice_id)
    if not voice:
        raise HTTPException(status_code=404, detail="voice not found")
    emotion = get_emotion(str(req.params.get("emotion_id") or ""))
    ref = emotion["ref_audio_path"] if emotion else voice.get("ref_audio_path")
    ref_text = emotion["ref_text"] if emotion else voice.get("ref_text")
    if real_ready() and (not ref or not Path(ref).exists() or not ref_text):
        raise HTTPException(status_code=400, detail="voice has no reference audio")
    if real_ready():
        preview_id = f"preview_{uuid.uuid4().hex[:12]}"
        out = OUTPUT_DIR / f"{preview_id}.wav"
        request = {
            "id": preview_id,
            "text": req.text,
            "ref": str(ref),
            "ref_text": ref_text,
            "out": str(out),
            "text_lang": str(voice.get("text_lang") or "zh"),
            "prompt_lang": str(voice.get("prompt_lang") or "zh"),
            "speed": req.params.get("speed", 1.0),
            "sample_steps": max(1, min(int(req.params.get("sample_steps") or 32), 64)),
            "text_split_method": str(req.params.get("text_split_method") or "cut1"),
            "seed": req.params.get("seed", -1),
            "s1_model": voice.get("s1_model"),
            "s2_model": voice.get("s2_model"),
        }
        try:
            get_real_engine().synthesize(request)
            return Response(content=out.read_bytes(), media_type="audio/wav")
        finally:
            out.unlink(missing_ok=True)
    duration = max(0.8, min(6.0, len(req.text) * 0.04))
    audio = make_wav(duration=duration, freq=440.0)
    return Response(
        content=audio,
        media_type="audio/wav",
        headers={"X-VoiceSmith-Mock": "1", "X-Sample-Rate": "32000"},
    )


@app.post("/api/v1/syntheses", status_code=202, dependencies=[Depends(require_token)])
def create_synthesis(req: SynthesisRequest) -> dict[str, Any]:
    voice = get_voice(req.voice_id)
    if not voice:
        raise HTTPException(status_code=404, detail="voice not found")
    if real_ready() and not voice.get("ref_audio_path"):
        raise HTTPException(status_code=400, detail="voice has no reference audio")
    if real_ready() and not voice_available(voice):
        raise HTTPException(status_code=400, detail="音色模型文件缺失，请重新训练或删除该音色")
    params = {**req.params, "project_path": req.project_path or ""}
    job = create_job(req.text, req.voice_id, params, req.request_id)
    if job["status"] == "queued":
        enqueue_synthesis(job["id"])
    return {"job_id": job["id"], "status": job["status"]}


def run_batch_jobs(batch_id: str, jobs: list[dict[str, Any]], voice: dict[str, Any], params: dict[str, Any]) -> None:
    for job in jobs:
        current = get_job(job["id"])
        if not current or current["status"] == "cancelled":
            continue
        if real_ready() and voice.get("ref_audio_path"):
            run_real_job(job["id"], job["text"], voice, params)
        else:
            run_mock_job(job["id"], job["text"])


@app.post("/api/v1/syntheses/batch", status_code=202, dependencies=[Depends(require_token)])
def create_batch(req: BatchSynthesisRequest) -> dict[str, Any]:
    voice = get_voice(req.voice_id)
    if not voice:
        raise HTTPException(status_code=404, detail="voice not found")
    if real_ready() and not voice.get("ref_audio_path"):
        raise HTTPException(status_code=400, detail="voice has no reference audio")
    texts = [text.strip() for text in req.texts if text.strip()]
    if not texts:
        raise HTTPException(status_code=400, detail="batch is empty")
    if any(len(text) > 10000 for text in texts):
        raise HTTPException(status_code=400, detail="one item exceeds 10,000 characters")
    batch_id = f"batch_{uuid.uuid4().hex[:12]}"
    params = {**req.params, "project_path": req.project_path or ""}
    jobs = []
    for index, text in enumerate(texts):
        request_id = f"{req.request_id}:{index}" if req.request_id else None
        jobs.append(create_job(text, req.voice_id, params, request_id, batch_id))
    for job in jobs:
        if job["status"] == "queued":
            enqueue_synthesis(job["id"])
    return {"batch_id": batch_id, "jobs": jobs}


@app.get("/api/v1/syntheses/batch/{batch_id}", dependencies=[Depends(require_token)])
def batch_status(batch_id: str) -> dict[str, Any]:
    with LOCK, closing(connect()) as conn:
        rows = conn.execute("SELECT * FROM jobs WHERE batch_id = ? ORDER BY created_at ASC", (batch_id,)).fetchall()
    if not rows:
        raise HTTPException(status_code=404, detail="batch not found")
    jobs = [job_row(row) for row in rows]
    done = [job for job in jobs if job["status"] in {"succeeded", "failed", "cancelled"}]
    progress = round(sum(job["progress"] for job in jobs) / len(jobs)) if jobs else 0
    return {
        "batch_id": batch_id,
        "jobs": jobs,
        "total": len(jobs),
        "done": len(done),
        "progress": progress,
        "status": "succeeded" if len(done) == len(jobs) and all(job["status"] == "succeeded" for job in jobs) else "running",
    }


@app.get("/api/v1/syntheses/batch/{batch_id}/zip", dependencies=[Depends(require_token)])
def batch_zip(batch_id: str) -> Response:
    with LOCK, closing(connect()) as conn:
        rows = conn.execute("SELECT * FROM jobs WHERE batch_id = ? ORDER BY created_at ASC", (batch_id,)).fetchall()
    if not rows:
        raise HTTPException(status_code=404, detail="batch not found")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for index, row in enumerate(rows, 1):
            path = row["audio_path"]
            if path and Path(path).exists():
                archive.write(path, f"{index:03d}_{row['id']}.wav")
    buffer.seek(0)
    return Response(
        buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{batch_id}.zip"'},
    )


@app.post("/api/v1/syntheses/batch/{batch_id}/cancel", dependencies=[Depends(require_token)])
def batch_cancel(batch_id: str) -> dict[str, Any]:
    with LOCK, closing(connect()) as conn:
        rows = conn.execute("SELECT id FROM jobs WHERE batch_id = ?", (batch_id,)).fetchall()
        for row in rows:
            conn.execute(
                "UPDATE jobs SET status='cancelled', finished_at=? WHERE id=? AND status IN ('queued','running')",
                (now_iso(), row["id"]),
            )
        conn.commit()
    return {"ok": True, "batch_id": batch_id}


@app.get("/api/v1/syntheses/{job_id}", dependencies=[Depends(require_token)])
def synthesis(job_id: str) -> dict[str, Any]:
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    return job


@app.get("/api/v1/syntheses/{job_id}/audio", dependencies=[Depends(require_token)])
def synthesis_audio(job_id: str) -> FileResponse:
    job = get_job(job_id)
    if not job or not job.get("audio_path"):
        raise HTTPException(status_code=404, detail="audio not ready")
    return FileResponse(job["audio_path"], media_type="audio/wav", filename=f"{job_id}.wav")


@app.get("/api/v1/syntheses/{job_id}/export", dependencies=[Depends(require_token)])
def synthesis_export(job_id: str, format: str = Query(default="mp3", pattern="^(wav|mp3)$")) -> FileResponse:
    job = get_job(job_id)
    if not job or not job.get("audio_path"):
        raise HTTPException(status_code=404, detail="audio not ready")
    wav = Path(job["audio_path"])
    if format == "wav":
        return FileResponse(wav, media_type="audio/wav", filename=f"{job_id}.wav")
    mp3 = wav.with_suffix(".mp3")
    if not mp3.exists():
        ffmpeg = str(engine_paths.ffmpeg_path() or "ffmpeg")
        try:
            subprocess.run(
                [ffmpeg, "-y", "-i", str(wav), "-codec:a", "libmp3lame", "-q:a", "2", str(mp3)],
                capture_output=True,
                timeout=120,
                check=True,
            )
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=500, detail=f"mp3 export failed: {exc}") from exc
    return FileResponse(mp3, media_type="audio/mpeg", filename=f"{job_id}.mp3")


@app.post("/api/v1/syntheses/{job_id}/cancel", dependencies=[Depends(require_token)])
def cancel_synthesis(job_id: str) -> dict[str, Any]:
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    if job["status"] in {"queued", "running"}:
        update_job(job_id, status="cancelled", finished_at=now_iso())
    return {"ok": True, "status": "cancelled"}


@app.get("/api/v1/jobs", dependencies=[Depends(require_token)])
def jobs(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
    return {"items": list_jobs(limit)}


@app.delete("/api/v1/jobs/{job_id}", dependencies=[Depends(require_token)])
def job_delete(job_id: str) -> dict[str, Any]:
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    audio_path = job.get("audio_path")
    if audio_path:
        target = Path(audio_path).resolve()
        roots = [OUTPUT_DIR.resolve(), (DATA_DIR.parent / "projects").resolve()]
        if any(target == root or root in target.parents for root in roots):
            target.unlink(missing_ok=True)
    with LOCK, closing(connect()) as conn:
        conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        conn.commit()
    return {"ok": True, "job_id": job_id}


@app.get("/api/v1/events")
async def events(
    job_id: str,
    token: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> StreamingResponse:
    if TOKEN and token != TOKEN and authorization != f"Bearer {TOKEN}":
        raise HTTPException(status_code=401, detail="invalid engine token")

    async def stream():
        last: Optional[str] = None
        while not STOP_EVENT.is_set():
            job = get_job(job_id)
            if not job:
                yield "event: error\ndata: {\"message\":\"job not found\"}\n\n"
                return
            payload = {
                "id": job["id"],
                "status": job["status"],
                "progress": job["progress"],
                "error": job.get("error"),
                "audio_url": job.get("audio_url"),
            }
            raw = json.dumps(payload, ensure_ascii=False)
            if raw != last:
                yield f"event: state\ndata: {raw}\n\n"
                last = raw
            if job["status"] in {"succeeded", "failed", "cancelled"}:
                return
            await asyncio.sleep(0.4)

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/shutdown")
def shutdown() -> dict[str, Any]:
    STOP_EVENT.set()
    SYNTH_QUEUE.put(None)  # type: ignore[arg-type]
    training_runner.cancel_all()
    task_queue.shutdown()
    engine = REAL_ENGINE
    if engine is not None:
        engine.stop()
    threading.Timer(0.2, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()
    return {"ok": True}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--token", type=str, default="")
    parser.add_argument("--data-dir", type=str, default=str(Path.cwd() / ".data"))
    args = parser.parse_args()

    global TOKEN, DATA_DIR, DB_PATH, OUTPUT_DIR, MODEL_DIR
    TOKEN = args.token
    DATA_DIR = Path(args.data_dir).resolve()
    DB_PATH = DATA_DIR / "voice_smith.db"
    OUTPUT_DIR = DATA_DIR / "outputs"
    MODEL_DIR = DATA_DIR / "models"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    os.environ[engine_paths.DATA_ENV] = str(DATA_DIR)
    mount_report = asset_store.refresh()
    engine_root = asset_store.ENGINE_ROOT
    init_db()
    training_runner.configure(DATA_DIR, engine_root)
    asr_engine.configure(DATA_DIR, engine_root)
    uvr5_engine.configure(DATA_DIR, engine_root)
    asset_install.configure(DATA_DIR, engine_root)
    migrate_model_store()
    training_runner.prune_all_checkpoints()
    recover_stale_trainings()
    task_queue.configure(DB_PATH, {"preprocess": preprocess_task})
    _ensure_synthesis_worker()

    print(f"VoiceSmith engine ready on http://127.0.0.1:{args.port}", flush=True)
    print(f"engine source: {engine_root}", flush=True)
    print(f"asset store:   {asset_store.ASSETS_ROOT}", flush=True)
    if mount_report.get("error"):
        print(f"asset mounts:  {mount_report['error']}", flush=True)
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="info")


if __name__ == "__main__":
    main()

