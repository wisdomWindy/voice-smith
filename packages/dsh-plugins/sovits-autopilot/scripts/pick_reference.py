"""Pick a clean 4-8s reference clip from a raw voice source.

The source is never modified: a new mono WAV is written to the plugin workspace.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import librosa
import numpy as np


def main() -> int:
    req = json.loads(sys.argv[1])
    source = Path(req["source"])
    out = Path(req["out"])
    ffmpeg = req["ffmpeg"]
    min_sec = float(req.get("min_sec", 4.0))
    max_sec = float(req.get("max_sec", 8.0))
    y, sr = librosa.load(str(source), sr=16000, mono=True)
    if y.size < sr:
        raise ValueError("source shorter than 1s")
    duration = len(y) / sr
    scan = min(duration, 180.0)
    y = y[: int(scan * sr)]
    # One global F0 pass; windows reuse it.
    f0, _, _ = librosa.pyin(y, fmin=70, fmax=500, sr=sr, frame_length=1024, hop_length=160)
    times = librosa.times_like(f0, sr=sr, hop_length=160)
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=160)[0]
    hop_t = 160 / sr
    best = None
    start = 0.0
    while start + min_sec <= scan:
        end = min(scan, start + max_sec)
        local_len = min(max_sec, end - start)
        mask = (times >= start) & (times < end)
        local_f0 = f0[mask]
        voiced = local_f0[np.isfinite(local_f0)]
        voiced_ratio = len(voiced) / max(1, len(local_f0))
        local_rms = rms[mask]
        clip = float(np.mean(local_rms > 0.98)) if local_rms.size else 1.0
        f0_std = float(np.std(12 * np.log2(voiced / 100.0))) if voiced.size > 3 else 99.0
        score = 0.55 * voiced_ratio + 0.25 * (1 - clip) + 0.20 * max(0.0, 1 - f0_std / 3.0)
        # Prefer 5-7s, slightly penalize very short windows.
        score -= abs(local_len - 5.5) / 20.0
        if best is None or score > best["score"]:
            best = {"start": start, "length": local_len, "score": score, "voiced_ratio": voiced_ratio, "f0_std": f0_std}
        start += 0.5
    if best is None:
        raise ValueError("no reference window")
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{best['start']:.3f}", "-t", f"{best['length']:.3f}",
        "-i", str(source), "-ac", "1", "-ar", "32000", str(out),
    ], check=True)
    print(json.dumps({
        "path": str(out),
        "start_sec": round(best["start"], 3),
        "duration_sec": round(best["length"], 3),
        "score": round(float(best["score"]), 4),
        "voiced_ratio": round(float(best["voiced_ratio"]), 4),
        "f0_std": round(float(best["f0_std"]), 4),
        "source": str(source),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
