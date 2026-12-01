"""UVR5 vocal/instrumental separation using the engine's HP2 model.

The UVR5 weights are assets (``<data>/assets/gpt-sovits/tools/uvr5/uvr5_weights``);
the separation code stays in the vendored engine source.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

import engine_paths

# Long recordings blow up UVR5's single-pass STFT (a 40 minute file needs a
# ~1 GiB complex array). Separate in short chunks and concatenate afterwards.
CHUNK_SECONDS = 300.0

_ROOT: Path | None = None
_ENGINE: Path | None = None
_WEIGHTS: Path | None = None
_MODEL = None
_LOCK = threading.Lock()


def _plain(path: Path) -> Path:
    """Drop the Windows verbatim prefix; UVR5 opens its model JSON with open()."""
    text = str(path)
    if text.startswith("\\\\?\\"):
        text = text[4:]
    return Path(text)


def configure(data_dir: Path, engine_root: Path) -> None:
    global _ROOT, _ENGINE, _WEIGHTS
    os.environ[engine_paths.DATA_ENV] = str(data_dir)
    _ROOT = data_dir / "uvr5"
    _ROOT.mkdir(parents=True, exist_ok=True)
    report = engine_paths.ensure_mounts(engine_root)
    _ENGINE = _plain(Path(report.get("engine_root") or engine_root))
    _WEIGHTS = _plain(engine_paths.weights_root())


def _load():
    global _MODEL
    assert _ENGINE is not None
    model_path = (_WEIGHTS or engine_paths.weights_root()) / "tools" / "uvr5" / "uvr5_weights" / "HP2_all_vocals.pth"
    if not model_path.exists():
        raise FileNotFoundError(f"UVR5 model not found: {model_path}")
    if _MODEL is None:
        tools = str(_ENGINE / "tools" / "uvr5")
        if tools not in sys.path:
            sys.path.insert(0, tools)
        for path in (str(_ENGINE / "runtime"), str(_ENGINE)):
            if path not in os.environ.get("PATH", ""):
                os.environ["PATH"] = path + os.pathsep + os.environ.get("PATH", "")
        from vr import AudioPre

        import torch

        device = "cuda" if torch.cuda.is_available() else "cpu"
        _MODEL = AudioPre(10, str(model_path), device, device == "cuda")
    return _MODEL


def _ffmpeg() -> str:
    found = engine_paths.ffmpeg_path()
    return str(found) if found else "ffmpeg"


def _run_ffmpeg(args: list[str]) -> None:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    subprocess.run(args, check=True, creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def _duration(path: Path) -> float:
    try:
        import soundfile as sf

        info = sf.info(str(path))
        return float(info.frames) / float(info.samplerate or 1)
    except Exception:  # noqa: BLE001
        return 0.0


def _split(path: Path, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    pattern = out_dir / "chunk_%03d.wav"
    _run_ffmpeg(
        [
            _ffmpeg(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(path),
            "-f",
            "segment",
            "-segment_time",
            str(int(CHUNK_SECONDS)),
            "-c:a",
            "pcm_s16le",
            str(pattern),
        ]
    )
    return sorted(out_dir.glob("chunk_*.wav"))


def _concat(paths: list[Path], out_path: Path) -> Path:
    list_path = out_path.with_suffix(".txt")
    lines = []
    for item in paths:
        text = str(item).replace("\\", "/").replace("'", "'\\''")
        lines.append(f"file '{text}'")
    list_path.write_text("\n".join(lines), encoding="utf-8")
    _run_ffmpeg(
        [
            _ffmpeg(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_path),
            "-c:a",
            "pcm_s16le",
            str(out_path),
        ]
    )
    return out_path


def separate(audio_path: Path, progress: Optional[Callable[[float], None]] = None) -> dict[str, Any]:
    assert _ROOT is not None
    audio_path = _plain(audio_path.resolve())
    if not audio_path.exists():
        raise FileNotFoundError(str(audio_path))
    work = _ROOT / uuid.uuid4().hex[:12]
    vocal_dir = work / "vocal"
    ins_dir = work / "instrumental"
    vocal_dir.mkdir(parents=True, exist_ok=True)
    ins_dir.mkdir(parents=True, exist_ok=True)
    if _duration(audio_path) > CHUNK_SECONDS:
        chunks = _split(audio_path, work / "chunks")
        vocal_parts: list[Path] = []
        ins_parts: list[Path] = []
        for index, chunk in enumerate(chunks):
            if progress:
                progress(index / max(1, len(chunks)))
            chunk_vocal = work / f"chunk_{index:03d}" / "vocal"
            chunk_ins = work / f"chunk_{index:03d}" / "instrumental"
            chunk_vocal.mkdir(parents=True, exist_ok=True)
            chunk_ins.mkdir(parents=True, exist_ok=True)
            with _LOCK:
                _load()._path_audio_(str(chunk), str(chunk_ins), str(chunk_vocal), "wav")
            vocal_parts.extend(sorted(chunk_vocal.glob("*")))
            ins_parts.extend(sorted(chunk_ins.glob("*")))
            if progress:
                progress((index + 1) / max(1, len(chunks)))
        if not vocal_parts:
            raise RuntimeError("UVR5 produced no vocal track")
        vocal_path = _concat(vocal_parts, work / "vocal_merged.wav")
        instrumental_path = _concat(ins_parts, work / "instrumental_merged.wav") if ins_parts else None
        return {
            "vocal_path": str(vocal_path),
            "instrumental_path": str(instrumental_path) if instrumental_path else None,
            "work_dir": str(work),
            "chunks": len(chunks),
        }
    with _LOCK:
        _load()._path_audio_(str(audio_path), str(ins_dir), str(vocal_dir), "wav")
    if progress:
        progress(1.0)
    vocals = sorted(vocal_dir.glob("*"))
    instrumentals = sorted(ins_dir.glob("*"))
    if not vocals:
        raise RuntimeError("UVR5 produced no vocal track")
    return {
        "vocal_path": str(vocals[0]),
        "instrumental_path": str(instrumentals[0]) if instrumentals else None,
        "work_dir": str(work),
    }
