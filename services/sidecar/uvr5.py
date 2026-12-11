"""Vocal cleanup pipeline: Roformer -> onnx dereverb -> optional DeEcho.

The UVR5 weights live in ``<data>/assets/gpt-sovits/tools/uvr5/uvr5_weights``;
the model code stays in the vendored engine source. Slicing and ASR are
unchanged - this module only produces the cleaned vocal track.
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

# Long recordings blow up single-pass spectral processing (a 40 minute file
# needs a ~1 GiB complex array). Process in short chunks and concatenate.
CHUNK_SECONDS = 300.0
ROFORMER_NAME = "model_bs_roformer_ep_317_sdr_12.9755"

_ROOT: Path | None = None
_ENGINE: Path | None = None
_WEIGHTS: Path | None = None
_LOCK = threading.Lock()
_MODELS: dict[str, Any] = {}


def _plain(path: Path) -> Path:
    """Drop the Windows verbatim prefix; upstream opens model JSON with open()."""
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


def _weights_dir() -> Path:
    assert _WEIGHTS is not None
    return _WEIGHTS / "tools" / "uvr5" / "uvr5_weights"


def _device() -> tuple[str, bool]:
    import torch

    cuda = torch.cuda.is_available()
    return ("cuda" if cuda else "cpu", cuda)


def _load_model(kind: str, deecho_agg: int = 0):
    key = f"{kind}:{deecho_agg}" if kind == "deecho" else kind
    with _LOCK:
        cached = _MODELS.get(key)
        if cached is not None:
            return cached
        assert _ENGINE is not None
        tools = str(_ENGINE / "tools" / "uvr5")
        for path in (tools, str(_ENGINE)):
            if path not in sys.path:
                sys.path.insert(0, path)
        for path in (str(_ENGINE / "runtime"), str(_ENGINE)):
            if path not in os.environ.get("PATH", ""):
                os.environ["PATH"] = path + os.pathsep + os.environ.get("PATH", "")
        device, cuda = _device()
        weights = _weights_dir()
        if kind == "roformer":
            from bsroformer import Roformer_Loader

            model_path = weights / f"{ROFORMER_NAME}.ckpt"
            config_path = weights / f"{ROFORMER_NAME}.yaml"
            if not model_path.exists():
                raise FileNotFoundError(f"UVR5 model not found: {model_path}")
            model = Roformer_Loader(
                model_path=str(model_path),
                config_path=str(config_path),
                device=device,
                is_half=cuda,
            )
        elif kind == "dereverb":
            from mdxnet import MDXNetDereverb

            model = MDXNetDereverb(15)
        elif kind == "deecho":
            from vr import AudioPreDeEcho

            model_path = weights / "VR-DeEchoAggressive.pth"
            if not model_path.exists():
                raise FileNotFoundError(f"UVR5 model not found: {model_path}")
            model = AudioPreDeEcho(
                agg=max(1, min(int(deecho_agg), 20)),
                model_path=str(model_path),
                device=device,
                is_half=cuda,
            )
        else:
            raise ValueError(f"unknown UVR5 model: {kind}")
        _MODELS[key] = model
        return model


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


def _prepare_input(source: Path, target: Path) -> Path:
    """UVR models are trained on 44.1 kHz stereo audio."""
    target.parent.mkdir(parents=True, exist_ok=True)
    _run_ffmpeg(
        [
            _ffmpeg(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-vn",
            "-ac",
            "2",
            "-ar",
            "44100",
            "-c:a",
            "pcm_s16le",
            str(target),
        ]
    )
    return target


def _first_audio(folder: Path) -> Optional[Path]:
    files = sorted(
        item
        for item in folder.glob("*")
        if item.is_file() and item.suffix.lower() in {".wav", ".flac", ".mp3"}
    )
    return files[0] if files else None


def _clean_vocal(
    source: Path,
    work: Path,
    tag: str,
    deecho_agg: int = 0,
    separate: bool = True,
    dereverb: bool = True,
) -> tuple[Path, Optional[Path]]:
    prepared = _prepare_input(source, work / f"{tag}_input.wav")
    instrumental: Optional[Path] = None
    if separate:
        vocal_dir = work / f"{tag}_roformer_vocal"
        ins_dir = work / f"{tag}_roformer_ins"
        _load_model("roformer")._path_audio_(str(prepared), str(ins_dir), str(vocal_dir), "wav")
        vocal = _first_audio(vocal_dir)
        if vocal is None:
            raise RuntimeError("Roformer produced no vocal track")
        instrumental = _first_audio(ins_dir)
    else:
        vocal = prepared

    if dereverb:
        dereverb_vocal = work / f"{tag}_dereverb_vocal"
        dereverb_other = work / f"{tag}_dereverb_other"
        _load_model("dereverb")._path_audio_(str(vocal), str(dereverb_other), str(dereverb_vocal), "wav")
        cleaned = _first_audio(dereverb_vocal)
        if cleaned is not None:
            vocal = cleaned

    if deecho_agg > 0:
        deecho_vocal = work / f"{tag}_deecho_vocal"
        deecho_other = work / f"{tag}_deecho_other"
        _load_model("deecho", deecho_agg)._path_audio_(str(vocal), str(deecho_other), str(deecho_vocal), "wav")
        deechoed = _first_audio(deecho_vocal)
        if deechoed is not None:
            vocal = deechoed

    return vocal, instrumental


def separate(
    audio_path: Path,
    progress: Optional[Callable[[float], None]] = None,
    deecho_agg: int = 0,
    separate: bool = True,
    dereverb: bool = True,
) -> dict[str, Any]:
    assert _ROOT is not None
    audio_path = _plain(audio_path.resolve())
    if not audio_path.exists():
        raise FileNotFoundError(str(audio_path))
    work = _ROOT / uuid.uuid4().hex[:12]
    work.mkdir(parents=True, exist_ok=True)

    chunks = _split(audio_path, work / "chunks") if _duration(audio_path) > CHUNK_SECONDS else [audio_path]
    vocals: list[Path] = []
    instrumentals: list[Path] = []
    for index, chunk in enumerate(chunks):
        if progress:
            progress(index / max(1, len(chunks)))
        vocal, instrumental = _clean_vocal(chunk, work, f"chunk_{index:03d}", deecho_agg, separate=separate, dereverb=dereverb)
        vocals.append(vocal)
        if instrumental is not None:
            instrumentals.append(instrumental)
        if progress:
            progress((index + 1) / max(1, len(chunks)))

    if not vocals:
        raise RuntimeError("vocal cleanup produced no vocal track")
    if len(vocals) > 1:
        vocal_path = _concat(vocals, work / "vocal_merged.wav")
    else:
        vocal_path = vocals[0]
    instrumental_path: Optional[Path] = None
    if instrumentals:
        instrumental_path = (
            _concat(instrumentals, work / "instrumental_merged.wav")
            if len(instrumentals) > 1
            else instrumentals[0]
        )
    return {
        "vocal_path": str(vocal_path),
        "instrumental_path": str(instrumental_path) if instrumental_path else None,
        "work_dir": str(work),
        "chunks": len(chunks),
        "deecho_agg": int(deecho_agg),
        "separate": bool(separate),
        "dereverb": bool(dereverb),
    }
