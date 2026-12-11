"""Lightweight cleanup classifier for SoVITS Autopilot.

This is a signal heuristic, not a learned separator:
- stereo width / L-R correlation can reveal accompaniment;
- energy decay after peaks estimates reverb;
- envelope autocorrelation estimates echo.

Mono sources cannot reliably reveal accompaniment, so the result is `unknown`
rather than a fabricated `none`.
"""

from __future__ import annotations

import json
import sys

import librosa
import numpy as np
import soundfile as sf
from scipy.signal import find_peaks


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def main() -> int:
    path = sys.argv[1]
    y, sr = librosa.load(path, sr=16000, mono=True)
    info = sf.info(path)
    if y.size < sr:
        raise ValueError("source shorter than 1s")

    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=160)[0]
    times = librosa.times_like(rms, sr=sr, hop_length=160)
    peaks, _ = find_peaks(rms, distance=int(0.12 * sr / 160), prominence=max(1e-6, float(np.std(rms) * 0.5)))
    decay_rates = []
    for peak in peaks:
        end = min(len(rms), peak + int(0.45 * sr / 160))
        segment = 20.0 * np.log10(np.maximum(rms[peak:end], 1e-9))
        if segment.size >= 8:
            t = times[peak:end] - times[peak]
            slope = float(np.polyfit(t, segment, 1)[0])
            if slope < 0:
                decay_rates.append(-slope)
    # Slow decay => more reverb. 0.1 dB/ms is a rough boundary.
    decay = float(np.median(decay_rates)) if decay_rates else 0.0
    reverb_score = clamp((60.0 - decay) / 50.0)

    # Echo: normalized autocorrelation of the energy envelope.
    env = rms - float(np.mean(rms))
    denom = float(np.dot(env, env))
    echo_score = 0.0
    if denom > 1e-12:
        corr = np.correlate(env, env, mode="full")[len(env) - 1:]
        corr = corr / denom
        low = max(1, int(0.05 * sr / 160))
        high = min(len(corr) - 1, int(0.45 * sr / 160))
        if high > low:
            echo_score = clamp(float(np.max(corr[low:high])))

    has_accompaniment = "unknown"
    stereo_correlation = None
    if info.channels >= 2:
        stereo, _ = librosa.load(path, sr=16000, mono=False)
        if stereo.ndim == 2 and stereo.shape[0] >= 2:
            left, right = stereo[0], stereo[1]
            if np.std(left) > 1e-9 and np.std(right) > 1e-9:
                stereo_correlation = float(np.corrcoef(left, right)[0, 1])
                has_accompaniment = "likely" if stereo_correlation < 0.75 else "none"

    print(json.dumps({
        "has_accompaniment": has_accompaniment,
        "stereo_correlation": None if stereo_correlation is None else round(stereo_correlation, 4),
        "reverb_score": round(reverb_score, 4),
        "echo_score": round(echo_score, 4),
        "decay_db_per_sec": round(decay, 3),
        "channels": info.channels,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
