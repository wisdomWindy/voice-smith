"""Acoustic stress / intonation analysis for SoVITS Autopilot.

This is an acoustic prosody analyzer, not a lexical stress labeller:
- F0 range, declination, phrase-final slopes, contour variability;
- energy-prominence peaks (stress-like), dynamic range;
- speech rate, pause ratio;
- optional duration-normalized contour comparison with a reference.

It outputs one 0..1 prosody score plus the raw metrics used to compute it.
"""

from __future__ import annotations

import json
import math
import sys

import librosa
import numpy as np
from scipy.signal import find_peaks

SR = 16000
HOP = 160
FRAME = 1024


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def bell(value: float, ideal_low: float, ideal_high: float, falloff: float) -> float:
    if ideal_low <= value <= ideal_high:
        return 1.0
    distance = ideal_low - value if value < ideal_low else value - ideal_high
    return clamp(1.0 - distance / falloff)


def contour_compare(a: np.ndarray, b: np.ndarray) -> float | None:
    if len(a) < 8 or len(b) < 8:
        return None
    n = min(len(a), len(b))
    aa = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(a)), a)
    bb = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(b)), b)
    if np.std(aa) < 1e-6 or np.std(bb) < 1e-6:
        return None
    return float(np.corrcoef(aa, bb)[0, 1])


def phrase_metrics(y: np.ndarray, sr: int, f0: np.ndarray, times: np.ndarray) -> list[dict]:
    intervals = librosa.effects.split(y, top_db=35, frame_length=FRAME, hop_length=HOP)
    phrases = []
    for start, end in intervals:
        start_t = start / sr
        end_t = end / sr
        mask = (times >= start_t) & (times <= end_t) & np.isfinite(f0)
        if np.count_nonzero(mask) < 4:
            continue
        local_f0 = f0[mask]
        local_t = times[mask]
        st = 12.0 * np.log2(local_f0 / 100.0)
        slope = float(np.polyfit(local_t - local_t[0], st, 1)[0]) if len(st) > 1 else 0.0
        tail_count = max(2, int(len(st) * 0.3))
        tail_slope = float(np.polyfit(local_t[-tail_count:] - local_t[-tail_count], st[-tail_count:], 1)[0]) if tail_count > 1 else 0.0
        phrases.append({
            "start": round(start_t, 3),
            "end": round(end_t, 3),
            "slope_st_per_sec": round(slope, 3),
            "tail_slope_st_per_sec": round(tail_slope, 3),
        })
    return phrases


def analyze(path: str) -> dict:
    y, sr = librosa.load(path, sr=SR, mono=True)
    if y.size == 0:
        raise ValueError("empty audio")
    duration = len(y) / sr
    f0, voiced_flag, _ = librosa.pyin(
        y, fmin=70, fmax=500, sr=sr, frame_length=FRAME, hop_length=HOP,
    )
    times = librosa.times_like(f0, sr=sr, hop_length=HOP)
    voiced = np.isfinite(f0)
    if np.count_nonzero(voiced) < 8:
        return {"score": 0.0, "error": "no voiced frames", "duration_sec": round(duration, 3)}

    semitones = 12.0 * np.log2(f0[voiced] / 100.0)
    f0_low, f0_high = np.percentile(semitones, [5, 95])
    f0_range = float(f0_high - f0_low)
    # Global declination: negative is normal for statements; extreme values penalized.
    declination = float(np.polyfit(times[voiced], semitones, 1)[0]) if np.count_nonzero(voiced) > 2 else 0.0

    rms = librosa.feature.rms(y=y, frame_length=FRAME, hop_length=HOP)[0]
    rms_smooth = np.convolve(rms, np.ones(5) / 5, mode="same")
    peak_distance = max(1, int(0.12 * sr / HOP))
    peaks, _ = find_peaks(rms_smooth, distance=peak_distance, prominence=max(1e-5, float(np.std(rms_smooth) * 0.4)))
    prominence_rate = len(peaks) / duration
    db = 20.0 * np.log10(np.maximum(rms_smooth, 1e-9))
    dynamic_range = float(np.percentile(db, 95) - np.percentile(db, 10))

    intervals = librosa.effects.split(y, top_db=35, frame_length=FRAME, hop_length=HOP)
    speech_sec = sum((end - start) for start, end in intervals) / sr
    pause_ratio = clamp(1.0 - speech_sec / duration) if duration > 0 else 0.0
    speech_rate = len(peaks) / max(0.5, speech_sec)

    phrases = phrase_metrics(y, sr, f0, times)
    tail_slopes = [item["tail_slope_st_per_sec"] for item in phrases]
    slope_variety = float(np.std(tail_slopes)) if len(tail_slopes) > 1 else 0.0
    contour = semitones
    contour_variability = float(np.std(np.diff(contour))) if len(contour) > 2 else 0.0

    intonation = (
        0.40 * bell(f0_range, 5.0, 12.0, 8.0)
        + 0.25 * bell(abs(declination), 0.02, 1.5, 2.5)
        + 0.20 * clamp(slope_variety / 2.0)
        + 0.15 * clamp(contour_variability / 0.8)
    )
    stress = (
        0.45 * bell(dynamic_range, 6.0, 20.0, 12.0)
        + 0.35 * bell(prominence_rate, 1.5, 6.0, 4.0)
        + 0.20 * clamp(slope_variety / 2.0)
    )
    rhythm = (
        0.60 * bell(pause_ratio, 0.03, 0.30, 0.35)
        + 0.40 * bell(speech_rate, 2.0, 7.0, 4.0)
    )
    score = clamp(0.40 * intonation + 0.35 * stress + 0.25 * rhythm)

    return {
        "score": round(score, 4),
        "duration_sec": round(duration, 3),
        "f0_range_semitones": round(f0_range, 3),
        "f0_declination_st_per_sec": round(declination, 4),
        "f0_contour_variability": round(contour_variability, 4),
        "phrase_count": len(phrases),
        "phrase_tail_slope_std": round(slope_variety, 4),
        "prominence_peaks_per_sec": round(prominence_rate, 3),
        "energy_dynamic_range_db": round(dynamic_range, 3),
        "speech_rate_peaks_per_sec": round(speech_rate, 3),
        "pause_ratio": round(pause_ratio, 4),
        "intonation_score": round(clamp(intonation), 4),
        "stress_score": round(clamp(stress), 4),
        "rhythm_score": round(clamp(rhythm), 4),
        "phrases": phrases[:20],
    }


def compare(candidate: dict, reference: dict) -> float | None:
    if not candidate.get("f0_range_semitones") or not reference.get("f0_range_semitones"):
        return None
    range_similarity = clamp(1.0 - abs(candidate["f0_range_semitones"] - reference["f0_range_semitones"]) / 12.0)
    declination_similarity = clamp(1.0 - abs(candidate["f0_declination_st_per_sec"] - reference["f0_declination_st_per_sec"]) / 2.0)
    return round(0.5 * range_similarity + 0.5 * declination_similarity, 4)


def main() -> int:
    req = json.loads(sys.argv[1])
    result = analyze(req["candidate"])
    if req.get("reference"):
        try:
            ref = analyze(req["reference"])
            result["reference"] = ref
            result["reference_similarity"] = compare(result, ref)
        except Exception as exc:  # noqa: BLE001
            result["reference_error"] = str(exc)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
