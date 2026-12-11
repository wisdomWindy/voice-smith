"""Training orchestration for GPT-SoVITS.

This module runs the upstream preparation scripts and S1/S2 training in a
background thread. It intentionally uses the engine's own scripts instead of
reimplementing model code.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

import soundfile as sf
import yaml

import dataset as dataset_qc
import engine_paths

CREATE_NO_WINDOW = 0x0800_0000 if os.name == "nt" else 0
CREATE_NEW_PROCESS_GROUP = 0x0000_0200 if os.name == "nt" else 0

ROOT: Optional[Path] = None
MODELS_ROOT: Optional[Path] = None
ENGINE: Optional[Path] = None
_WEIGHTS: Optional[Path] = None
_LOCK = threading.Lock()
_CURRENT: dict[str, subprocess.Popen[str]] = {}
_RUNNING: set[str] = set()
_CANCEL: set[str] = set()


class TrainingCancelled(Exception):
    pass


def _plain(path: Path | str) -> Path:
    """Drop the Windows extended-length prefix.

    The app passes the engine root as ``\\?\D:\...``. ``importlib`` turns a
    relative script path into an extended absolute path while keeping forward
    slashes, and Windows then rejects it with ``OSError: [Errno 22]`` (this is
    what broke G2PW during 1-get-text). Normalising the cwd and args avoids it.
    """
    text = str(path)
    if text.startswith("\\\\?\\"):
        text = text[4:]
    return Path(text)

def configure(data_dir: Path, engine_root: Path) -> None:
    global ROOT, MODELS_ROOT, ENGINE, _WEIGHTS
    data_dir = _plain(data_dir)
    ROOT = data_dir / "training"
    MODELS_ROOT = data_dir.parent / "models"
    os.environ[engine_paths.DATA_ENV] = str(data_dir)
    report = engine_paths.ensure_mounts(_plain(engine_root))
    ENGINE = _plain(report.get("engine_root") or engine_root)
    _WEIGHTS = _plain(engine_paths.weights_root())
    ROOT.mkdir(parents=True, exist_ok=True)
    MODELS_ROOT.mkdir(parents=True, exist_ok=True)


def _weights() -> Path:
    assert _WEIGHTS is not None
    return _WEIGHTS


def is_running(job_id: str) -> bool:
    with _LOCK:
        return job_id in _RUNNING


def any_running() -> bool:
    with _LOCK:
        return bool(_RUNNING)


def request_cancel(job_id: str) -> None:
    with _LOCK:
        _CANCEL.add(job_id)
        proc = _CURRENT.get(job_id)
    if proc and proc.poll() is None:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                creationflags=CREATE_NO_WINDOW,
            )
        else:
            proc.terminate()


def cancel_all() -> None:
    with _LOCK:
        ids = list(_CURRENT)
    for job_id in ids:
        request_cancel(job_id)


def log_tail(job_id: str, limit: int = 12000) -> str:
    if ROOT is None:
        return ""
    path = ROOT / "logs" / f"{job_id}.log"
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[-limit:]


def _append(log_path: Path, text: str) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(text.rstrip() + "\n")


def _check_cancel(job_id: str) -> None:
    if job_id in _CANCEL:
        raise TrainingCancelled


def _log_has_oom(log_path: Path) -> bool:
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")[-8000:].lower()
    except Exception:
        return False
    return "out of memory" in text or "outofmemoryerror" in text or "cuda error: out of memory" in text or "memory allocation failure" in text


# The packaged runtime uses an embedded CPython whose ``._pth`` file disables
# PYTHONPATH. Engine scripts still import ``text.cleaner`` / ``tools.*`` from the
# GPT_SoVITS tree, so inject those directories before running the script.
# ``tools/my_utils.py`` also imports gradio for UI warnings that the headless
# stages never call, so a no-op module stands in when gradio is absent.
_ENGINE_PATH_BOOTSTRAP = (
    "import importlib.util, os, runpy, sys, types\n"
    "root = sys.argv[1]\n"
    "target = sys.argv[2]\n"
    "sys.path[:0] = [p for p in (os.path.join(root, 'GPT_SoVITS'), root) if p and p not in sys.path]\n"
    "if importlib.util.find_spec('gradio') is None:\n"
    "    stub = types.ModuleType('gradio')\n"
    "    stub.__file__ = '<gradio-stub>'\n"
    "    stub.__getattr__ = lambda name: (lambda *a, **k: None)\n"
    "    sys.modules['gradio'] = stub\n"
    "sys.argv = [target] + sys.argv[3:]\n"
    "runpy.run_path(target, run_name='__main__')\n"
)


def _python_command(script: Path, engine: Path) -> list[str]:
    script = _plain(script)
    engine = _plain(engine)
    if getattr(sys, "frozen", False):
        return [sys.executable, "--run-script", str(script), "--engine", str(engine)]
    if script.name.startswith("s2_train_v3"):
        wrapper = Path(__file__).resolve().parent / "v5_train.py"
        return [sys.executable, "-c", _ENGINE_PATH_BOOTSTRAP, str(engine), str(wrapper), str(script)]
    return [sys.executable, "-c", _ENGINE_PATH_BOOTSTRAP, str(engine), str(script)]


def _tail(path: Path, size: int = 16000) -> str:
    try:
        with path.open("rb") as handle:
            handle.seek(max(0, path.stat().st_size - size))
            return handle.read().decode("utf-8", "ignore")
    except OSError:
        return ""


def _training_stats(log_path: Path, label: str) -> Optional[tuple[str, int]]:
    text = _tail(log_path)
    stage = label.split()[0]
    marker = f"=== {stage} train"
    if marker in text:
        text = text.rsplit(marker, 1)[-1]
    steps = re.findall(r"(\d+)\s*/\s*(\d+)", text)
    if not steps:
        return None
    current, total = 0, 0
    for raw_current, raw_total in reversed(steps):
        try:
            cur, tot = int(raw_current), int(raw_total)
        except ValueError:
            continue
        if tot and 0 <= cur <= tot:
            current, total = cur, tot
            break
    if not total:
        return None
    epochs = (
        re.findall(r"Epoch\s*(\d+)", text)
        if stage == "S1"
        else re.findall(r"Train Epoch:\s*(\d+)", text)
    )
    epoch = int(epochs[-1]) if epochs else 0
    if label.startswith("S1"):
        shown_epoch = epoch + 1
        global_step = epoch * total + current
        progress = 75 + round(20 * (current / total))
    else:
        shown_epoch = epoch or 1
        global_step = (max(epoch, 1) - 1) * total + current
        progress = 55 + round(20 * (current / total))
    stage_label = "GPT" if label.startswith("S1") else "SoVITS"
    detail = f"{stage_label} 阶段 · 第 {shown_epoch} 轮 · {current}/{total} 步 · 累计 {global_step} 步"
    return detail, min(progress, 99)


def _prune_s2_checkpoints(s2_dir: Path) -> None:
    """Keep only the newest optimizer checkpoint and one final weight."""
    try:
        dirs = [s2_dir, s2_dir.with_name(s2_dir.name + "_lora_32")]
        for folder in dirs:
            g_files = sorted(folder.glob("G_*.pth"), key=lambda item: item.stat().st_mtime)
            for old in g_files[:-1]:
                old.unlink(missing_ok=True)
        finals = sorted(
            (item for item in s2_dir.glob("*_e*_s*.pth") if item.is_file()),
            key=lambda item: item.stat().st_mtime,
        )
        for old in finals[:-1]:
            old.unlink(missing_ok=True)
    except OSError:
        pass


def prune_all_checkpoints() -> None:
    if MODELS_ROOT is None or not MODELS_ROOT.is_dir():
        return
    for experiment in MODELS_ROOT.iterdir():
        if experiment.is_dir():
            _prune_s2_checkpoints(experiment / "logs_s2_v4")


def _run(
    job_id: str,
    label: str,
    command: list[str],
    cwd: Path,
    env: dict[str, str],
    log_path: Path,
    on_run_update: Optional[Callable[[str, int], None]] = None,
    prune_dir: Optional[Path] = None,
) -> None:
    _check_cancel(job_id)
    _append(log_path, f"\n=== {label} ===\n$ {' '.join(command)}")
    # PyTorch 2.6 defaults weights_only=True; upstream checkpoints store Path
    # objects in their hyper-parameters, so resuming must opt out explicitly.
    env.setdefault("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")
    log_file = log_path.open("a", encoding="utf-8")
    try:
        proc = subprocess.Popen(
            command,
            cwd=str(_plain(cwd)),
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
        )
        with _LOCK:
            _CURRENT[job_id] = proc
        last_detail = ""
        last_prune = 0.0
        while proc.poll() is None:
            if job_id in _CANCEL:
                request_cancel(job_id)
                raise TrainingCancelled()
            if prune_dir is not None and time.time() - last_prune > 2:
                last_prune = time.time()
                _prune_s2_checkpoints(prune_dir)
            if on_run_update and label.startswith(("S1", "S2")):
                stats = _training_stats(log_path, label)
                if stats and stats[0] != last_detail:
                    last_detail = stats[0]
                    on_run_update(stats[0], stats[1])
            time.sleep(0.5)
        if job_id in _CANCEL:
            raise TrainingCancelled()
        if proc.returncode != 0:
            raise RuntimeError(f"{label} failed (exit {proc.returncode}); see training log")
        _append(log_path, f"=== {label} OK ===")
    finally:
        log_file.close()
        with _LOCK:
            _CURRENT.pop(job_id, None)


def _validate_dataset(list_path: Path) -> tuple[list[dict[str, Any]], Path, float]:
    entries: list[dict[str, Any]] = []
    total = 0.0
    for line_no, raw in enumerate(list_path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|", 3)
        if len(parts) != 4:
            raise ValueError(f"line {line_no}: expected path|speaker|lang|text")
        path, speaker, lang, text = (part.strip() for part in parts)
        wav = Path(path)
        if not wav.exists():
            raise ValueError(f"line {line_no}: audio not found: {wav}")
        if not text:
            raise ValueError(f"line {line_no}: empty transcript")
        info = sf.info(str(wav))
        total += float(info.duration)
        entries.append({"path": str(wav), "speaker": speaker or "speaker", "lang": lang or "zh", "text": text})
    if not entries:
        raise ValueError("dataset list is empty")
    return entries, Path(entries[0]["path"]).parent, total


def _base_env() -> dict[str, str]:
    assert ENGINE is not None
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{ENGINE / 'GPT_SoVITS'}{os.pathsep}{ENGINE}"
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["HF_ENDPOINT"] = env.get("HF_ENDPOINT", "https://hf-mirror.com")
    env["OMP_NUM_THREADS"] = "4"
    env["PATH"] = f"{ENGINE}{os.pathsep}{env.get('PATH', '')}"
    env[engine_paths.ENGINE_ENV] = str(ENGINE)
    env[engine_paths.ASSETS_ENV] = str(engine_paths.assets_root())
    env[engine_paths.DATA_ENV] = str(ROOT.parent if ROOT is not None else engine_paths.data_root())
    env["bert_path"] = str(_weights() / "GPT_SoVITS" / "pretrained_models" / "chinese-roberta-wwm-ext-large")
    return env


def _write_s1(exp_dir: Path, epochs: int, batch_size: int, num_workers: int = 1) -> Path:
    assert ENGINE is not None
    config = {
        "train": {
            "seed": 1234,
            "epochs": int(epochs),
            "batch_size": int(batch_size),
            "save_every_n_epoch": 1,
            "precision": "16-mixed",
            "gradient_clip": 1.0,
            "if_save_latest": True,
            "if_save_every_weights": True,
            "half_weights_save_dir": str(exp_dir / "logs_s1"),
            "exp_name": exp_dir.name,
        },
        "optimizer": {"lr": 0.01, "lr_init": 0.00001, "lr_end": 0.0001, "warmup_steps": 2000, "decay_steps": 40000},
        "data": {"max_eval_sample": 8, "max_sec": 20, "num_workers": int(num_workers), "pad_val": 1024},
        "model": {
            "vocab_size": 1025,
            "phoneme_vocab_size": 732,
            "embedding_dim": 512,
            "hidden_dim": 512,
            "head": 16,
            "linear_units": 2048,
            "n_layer": 24,
            "dropout": 0,
            "EOS": 1024,
            "random_bert": 0,
        },
        "inference": {"top_k": 15},
        "train_semantic_path": str(exp_dir / "6-name2semantic-0.tsv"),
        "train_phoneme_path": str(exp_dir / "2-name2text-0.txt"),
        "output_dir": str(exp_dir / "logs_s1"),
        "pretrained_s1": str(_weights() / "GPT_SoVITS" / "pretrained_models" / "s1v3.ckpt"),
    }
    path = exp_dir / "s1.yaml"
    path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


def _write_s2(exp_dir: Path, epochs: int, segment_size: int = 20480, num_workers: int = 1, lora_rank: int = 32) -> Path:
    assert ENGINE is not None
    base = json.loads((ENGINE / "GPT_SoVITS" / "configs" / "s2.json").read_text(encoding="utf-8"))
    base["train"].update(
        {
            "epochs": int(epochs),
            "batch_size": 1,
            "segment_size": int(segment_size),
            "log_interval": 1,
            "eval_interval": 1000,
            "grad_ckpt": True,
            "gpu_numbers": "0",
            "save_every_epoch": 1,
            "if_save_latest": 1,
            "if_save_every_weights": True,
            "lora_rank": int(lora_rank),
            "pretrained_s2G": str(
                _weights() / "GPT_SoVITS" / "pretrained_models" / "gsv-v4-pretrained" / "s2Gv4.pth"
            ),
            "pretrained_s2D": "",
        }
    )
    base["data"]["exp_dir"] = str(exp_dir)
    base["data"]["num_workers"] = int(num_workers)
    base["model"]["version"] = "v4"
    base["model"]["gin_channels"] = 512
    base["s2_ckpt_dir"] = str(exp_dir / "logs_s2_v4")
    base["name"] = exp_dir.name
    base["save_weight_dir"] = str(exp_dir / "logs_s2_v4")
    path = exp_dir / "s2.json"
    path.write_text(json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _newest(path: Path, pattern: str) -> Optional[Path]:
    files = sorted(path.glob(pattern), key=lambda item: item.stat().st_mtime)
    return files[-1] if files else None


def _cached_features_ready(exp_dir: Path, list_path: Path) -> bool:
    text = exp_dir / "2-name2text-0.txt"
    semantic = exp_dir / "6-name2semantic-0.tsv"
    required_dirs = [exp_dir / "3-bert", exp_dir / "4-cnhubert", exp_dir / "5-wav32k", exp_dir / "7-sv_cn"]
    if not text.is_file() or text.stat().st_size < 10:
        return False
    if not semantic.is_file() or semantic.stat().st_size < 10:
        return False
    if not list_path.is_file():
        return False
    cutoff = list_path.stat().st_mtime
    if text.stat().st_mtime + 1 < cutoff or semantic.stat().st_mtime + 1 < cutoff:
        return False
    for folder in required_dirs:
        if not folder.is_dir() or not any(folder.iterdir()):
            return False
        if folder.stat().st_mtime + 1 < cutoff:
            return False
    return True


def run_training(job_id: str, spec: dict[str, Any], on_update: Callable[..., None]) -> None:
    assert ROOT is not None and ENGINE is not None
    with _LOCK:
        _RUNNING.add(job_id)
    engine_paths.ensure_mounts(ENGINE)
    resume = bool(spec.get("resume"))
    log_path = Path(str(spec.get("log_path") or (ROOT / "logs" / f"{job_id}.log")))
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if resume and log_path.exists():
        _append(log_path, "\n=== resume training ===\n")
    else:
        log_path.write_text("", encoding="utf-8")
    exp_name = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", str(spec.get("exp_name") or "voice"))[:40] or "voice"
    override = str(spec.get("exp_dir") or "").strip()
    exp_dir = Path(override) if override else (MODELS_ROOT or ROOT) / f"{exp_name}_{job_id[-6:]}"
    exp_dir.mkdir(parents=True, exist_ok=True)
    free_bytes = shutil.disk_usage(str(exp_dir)).free
    if free_bytes < 8 * 1024**3:
        raise RuntimeError(f"磁盘剩余空间不足（{free_bytes / 1024**3:.1f}GB），请先清理旧检查点再训练")
    # Persist the experiment directory immediately: a pause/failure still needs
    # it to find the checkpoints when the user continues training.
    on_update(job_id, output_dir=str(exp_dir), detail="继续训练" if resume else "准备训练")

    try:
        on_update(job_id, stage="validate", progress=3, detail="校验数据集")
        list_path = Path(str(spec["dataset_list"])).expanduser().resolve()
        if not list_path.exists():
            raise ValueError(f"dataset list not found: {list_path}")
        entries, wav_dir, total = _validate_dataset(list_path)
        if total < 60 and not spec.get("force"):
            raise ValueError(f"dataset is {total:.1f}s; need at least 60s (or set force)")
        qc = dataset_qc.analyze_dataset(list_path)
        if qc["blocking"] and not spec.get("force"):
            raise ValueError("dataset QC: " + "; ".join(qc["blocking"][:3]))
        _append(
            log_path,
            f"dataset: {len(entries)} files, {total:.1f}s, wav_dir={wav_dir}; "
            f"qc_errors={len(qc['errors'])}, qc_blocking={len(qc['blocking'])}",
        )

        env = _base_env()
        gpt = ENGINE / "GPT_SoVITS"
        common = {
            "inp_text": str(list_path),
            "inp_wav_dir": str(wav_dir),
            "exp_name": exp_dir.name,
            "i_part": "0",
            "all_parts": "1",
            "opt_dir": str(exp_dir),
            "is_half": "True",
            "version": "v4",
        }

        if resume and _cached_features_ready(exp_dir, list_path):
            _append(log_path, "=== resume: reuse cached preprocessing features ===")
            if not (exp_dir / "2-name2text.txt").exists():
                shutil.copy2(exp_dir / "2-name2text-0.txt", exp_dir / "2-name2text.txt")
            on_update(job_id, stage="prepared", progress=55, detail="复用预处理特征")
        else:
            on_update(job_id, stage="text", progress=12, detail="文本与 BERT 特征")
            env1 = {**env, **common, "bert_pretrained_dir": str(_weights() / "GPT_SoVITS" / "pretrained_models" / "chinese-roberta-wwm-ext-large")}
            _run(job_id, "1-get-text", _python_command(gpt / "prepare_datasets" / "1-get-text.py", ENGINE), ENGINE, env1, log_path)
            text_out = exp_dir / "2-name2text-0.txt"
            if not text_out.exists() or text_out.stat().st_size < 10:
                raise RuntimeError("1-get-text produced no usable text; see training log")

            on_update(job_id, stage="hubert", progress=28, detail="HuBERT 与 32k 音频")
            env2 = {**env, **common, "cnhubert_base_dir": str(_weights() / "GPT_SoVITS" / "pretrained_models" / "chinese-hubert-base")}
            _run(job_id, "2-get-hubert", _python_command(gpt / "prepare_datasets" / "2-get-hubert-wav32k.py", ENGINE), ENGINE, env2, log_path)

            on_update(job_id, stage="sv", progress=40, detail="说话人向量")
            env_sv = {**env, **common, "sv_path": str(_weights() / "GPT_SoVITS" / "pretrained_models" / "sv" / "pretrained_eres2netv2w24s4ep4.ckpt")}
            _run(job_id, "2-get-sv", _python_command(gpt / "prepare_datasets" / "2-get-sv.py", ENGINE), ENGINE, env_sv, log_path)

            on_update(job_id, stage="semantic", progress=50, detail="语义 token")
            semantic_cfg = json.loads((gpt / "configs" / "s2.json").read_text(encoding="utf-8"))
            semantic_cfg["model"].pop("version", None)
            semantic_cfg["model"]["gin_channels"] = 512
            semantic_cfg_path = exp_dir / "s2_semantic.json"
            semantic_cfg_path.write_text(json.dumps(semantic_cfg, ensure_ascii=False), encoding="utf-8")
            env3 = {
                **env,
                **common,
                "pretrained_s2G": str(
                    _weights() / "GPT_SoVITS" / "pretrained_models" / "gsv-v4-pretrained" / "s2Gv4.pth"
                ),
                "s2config_path": str(semantic_cfg_path),
            }
            _run(job_id, "3-get-semantic", _python_command(gpt / "prepare_datasets" / "3-get-semantic.py", ENGINE), ENGINE, env3, log_path)
            semantic_out = exp_dir / "6-name2semantic-0.tsv"
            if not semantic_out.exists() or semantic_out.stat().st_size < 10:
                raise RuntimeError("3-get-semantic produced no usable tokens; see training log")

            shutil.copy2(exp_dir / "2-name2text-0.txt", exp_dir / "2-name2text.txt")

        s1_epochs = max(1, min(int(spec.get("s1_epochs", 15)), 100000))
        s2_epochs = max(1, min(int(spec.get("s2_epochs", 4)), 100000))
        lora_rank = max(1, min(int(spec.get("lora_rank", 32)), 256))
        batch = max(1, min(int(spec.get("batch_size", 2)), 8))
        num_workers = max(1, min(int(spec.get("num_workers", 2)), 8))
        def run_s2() -> None:
            on_update(job_id, stage="s2", phase="s2", progress=55, detail="SoVITS 阶段训练")
            s2_config = _write_s2(exp_dir, s2_epochs, num_workers=num_workers, lora_rank=lora_rank)
            try:
                _run(job_id, "S2 train", _python_command(gpt / "s2_train_v3_lora.py", ENGINE) + ["-c", str(s2_config)], gpt, env, log_path, lambda detail, progress: on_update(job_id, stage="s2", phase="s2", progress=progress, detail=detail), exp_dir / "logs_s2_v4")
            except RuntimeError:
                if not _log_has_oom(log_path):
                    raise
                _append(log_path, "=== S2 OOM detected; retry with segment_size=10240 ===")
                on_update(job_id, stage="s2", phase="s2", progress=55, detail="SoVITS 阶段 OOM 自愈 · segment=10240")
                s2_config = _write_s2(exp_dir, s2_epochs, segment_size=10240, num_workers=num_workers, lora_rank=lora_rank)
                _run(job_id, "S2 train (OOM retry)", _python_command(gpt / "s2_train_v3_lora.py", ENGINE) + ["-c", str(s2_config)], gpt, env, log_path, lambda detail, progress: on_update(job_id, stage="s2", phase="s2", progress=progress, detail=detail), exp_dir / "logs_s2_v4")

        def run_s1() -> None:
            nonlocal batch
            on_update(job_id, stage="s1", phase="s1", progress=75, detail="GPT 阶段训练")
            s1_config = _write_s1(exp_dir, s1_epochs, batch, num_workers)
            oom_retries = 0
            while True:
                try:
                    _run(job_id, "S1 train", _python_command(gpt / "s1_train.py", ENGINE) + ["-c", str(s1_config)], gpt, env, log_path, lambda detail, progress: on_update(job_id, stage="s1", phase="s1", progress=progress, detail=detail))
                    break
                except RuntimeError:
                    if batch <= 1 or oom_retries >= 3 or not _log_has_oom(log_path):
                        raise
                    batch = max(1, batch // 2)
                    oom_retries += 1
                    _append(log_path, f"=== S1 OOM detected; retry {oom_retries} with batch={batch} ===")
                    on_update(job_id, stage="s1", phase="s1", progress=75, detail=f"GPT 阶段 OOM 自愈 · batch={batch}")
                    s1_config = _write_s1(exp_dir, s1_epochs, batch, num_workers)

        # Match the WebUI order: SoVITS first, then GPT.
        run_s2()
        run_s1()

        s1_model = _newest(exp_dir / "logs_s1", f"{exp_dir.name}-e{s1_epochs}.ckpt") or _newest(exp_dir / "logs_s1", "*.ckpt")
        s2_model = (
            _newest(exp_dir / "logs_s2_v4", f"{exp_dir.name}_e{s2_epochs}_s*.pth")
            or _newest(exp_dir / "logs_s2_v4", "*_s*.pth")
            or _newest(exp_dir / "logs_s2_v4", "G_*.pth")
        )
        on_update(
            job_id,
            stage="done",
            progress=100,
            detail="训练完成",
            output_dir=str(exp_dir),
            s1_model=str(s1_model) if s1_model else None,
            s2_model=str(s2_model) if s2_model else None,
        )
    except TrainingCancelled:
        _append(log_path, "training stopped by user; checkpoints kept for resume")
        stopped_s1 = _newest(exp_dir / "logs_s1", "*.ckpt")
        stopped_s2 = _newest(exp_dir / "logs_s2_v4", "*_s*.pth") or _newest(exp_dir / "logs_s2_v4", "G_*.pth")
        if stopped_s1 and stopped_s2:
            on_update(
                job_id,
                stage="done",
                progress=100,
                detail="训练完成",
                output_dir=str(exp_dir),
                s1_model=str(stopped_s1),
                s2_model=str(stopped_s2),
            )
        else:
            on_update(
                job_id,
                stage="cancelled",
                progress=0,
                detail="已停止，可继续",
                output_dir=str(exp_dir),
                s1_model=str(stopped_s1) if stopped_s1 else None,
                s2_model=str(stopped_s2) if stopped_s2 else None,
            )
    except Exception as exc:  # noqa: BLE001
        _append(log_path, f"training failed: {exc}")
        on_update(job_id, stage="failed", progress=0, detail=str(exc)[:1000])
    finally:
        with _LOCK:
            _CANCEL.discard(job_id)
            _CURRENT.pop(job_id, None)
            _RUNNING.discard(job_id)
