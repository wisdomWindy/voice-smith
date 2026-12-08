"""Forced-aligned word stress labels for SoVITS Autopilot.

Uses a Chinese Wav2Vec2 CTC model + torchaudio forced_align to obtain
character-level time spans, then aggregates them into jieba words and labels
acoustic prominence (primary / secondary / weak).

This is word-level acoustic prominence, not a dictionary lexical-stress label.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "vendor"))

import jieba
import numpy as np
import torch
import torchaudio
from transformers import Wav2Vec2CTCTokenizer, Wav2Vec2FeatureExtractor, Wav2Vec2ForCTC, Wav2Vec2Processor

SR = 16000
PUNCT = re.compile(r"[\s，。！？、；：,.!?;:\"'“”‘’（）()《》【】\[\]—\-]")
_CACHE: dict[str, object] = {}


def load(model_dir: Path):
    key = str(model_dir)
    if key in _CACHE:
        return _CACHE[key]
    tokenizer = Wav2Vec2CTCTokenizer(
        str(model_dir / "vocab.json"),
        unk_token="<unk>",
        pad_token="<pad>",
        word_delimiter_token="|",
    )
    feature = Wav2Vec2FeatureExtractor.from_pretrained(str(model_dir))
    processor = Wav2Vec2Processor(feature_extractor=feature, tokenizer=tokenizer)
    model = Wav2Vec2ForCTC.from_pretrained(str(model_dir))
    model.eval()
    _CACHE[key] = (processor, tokenizer, model)
    return _CACHE[key]


def main() -> int:
    raw = sys.argv[1]
    req = json.loads(Path(raw).read_text(encoding="utf-8")) if Path(raw).is_file() else json.loads(raw)
    audio = Path(req["audio"])
    text = str(req.get("text") or "")
    model_dir = Path(req["model_dir"])
    if not model_dir.is_dir():
        raise FileNotFoundError(f"alignment model not found: {model_dir}")

    processor, tokenizer, model = load(model_dir)
    raw_wav, sr = torchaudio.load(str(audio))
    if raw_wav.shape[0] > 1:
        raw_wav = raw_wav.mean(dim=0, keepdim=True)
    if sr != SR:
        raw_wav = torchaudio.functional.resample(raw_wav, sr, SR)
    wav = raw_wav.squeeze(0).numpy()
    if wav.size < SR // 2:
        raise ValueError("audio too short for alignment")
    inputs = processor(wav, sampling_rate=SR, return_tensors="pt")
    with torch.inference_mode():
        logits = model(inputs.input_values).logits
    log_probs = torch.log_softmax(logits, dim=-1)
    T = log_probs.shape[1]

    chars = []
    for char in text:
        if PUNCT.match(char):
            continue
        token_id = tokenizer.convert_tokens_to_ids(char)
        if token_id is None or token_id == tokenizer.unk_token_id:
            continue
        chars.append(char)
    if len(chars) < 2:
        raise ValueError("no alignable characters")
    if len(chars) + 1 > T:
        raise ValueError(f"text too long for audio alignment: chars={len(chars)} frames={T}")
    targets = torch.tensor([tokenizer.convert_tokens_to_ids(char) for char in chars], dtype=torch.int64).unsqueeze(0)
    lengths = torch.tensor([T], dtype=torch.int64)
    target_lengths = torch.tensor([len(chars)], dtype=torch.int64)
    alignment, _ = torchaudio.functional.forced_align(log_probs, targets, lengths, target_lengths, blank=0)
    path = alignment[0].tolist()

    # forced_align returns target token ids per frame (plus blank 0).
    token_ids = targets[0].tolist()
    token_spans = []
    for token_id in token_ids:
        frames = [i for i, value in enumerate(path) if value == token_id]
        if not frames:
            token_spans.append(None)
        else:
            token_spans.append((frames[0] / T * len(wav) / SR, (frames[-1] + 1) / T * len(wav) / SR))

    with torch.inference_mode():
        f0_tensor = torchaudio.functional.detect_pitch_frequency(raw_wav, sample_rate=SR, frame_time=0.01)
    f0 = f0_tensor.squeeze(0).numpy()
    f0[f0 <= 0] = np.nan
    frame = 160
    hop = 160
    if wav.size < frame:
        raise ValueError("audio too short for prosody")
    frames = np.lib.stride_tricks.sliding_window_view(wav, frame)[::hop]
    rms = np.sqrt(np.mean(frames * frames, axis=1))
    db = 20.0 * np.log10(np.maximum(rms, 1e-9))
    n_frames = min(len(f0), len(db))
    f0 = f0[:n_frames]
    db = db[:n_frames]
    times = np.arange(n_frames) * 0.01

    words = []
    cursor = 0
    for word in jieba.cut(text):
        word_chars = [char for char in word if not PUNCT.match(char)]
        if not word_chars:
            continue
        start_index = cursor
        cursor += len(word_chars)
        spans = [token_spans[i] for i in range(start_index, min(cursor, len(token_spans))) if token_spans[i]]
        if not spans:
            continue
        start = min(item[0] for item in spans)
        end = max(item[1] for item in spans)
        mask = (times >= start) & (times < end)
        local_f0 = f0[mask & np.isfinite(f0)]
        local_db = db[mask]
        words.append({
            "word": word,
            "start": round(float(start), 3),
            "end": round(float(end), 3),
            "duration": round(float(end - start), 3),
            "f0_median_hz": round(float(np.median(local_f0)), 1) if local_f0.size else None,
            "energy_db": round(float(np.median(local_db)), 2) if local_db.size else None,
        })

    if not words:
        raise ValueError("no aligned words")
    f0_values = np.array([item["f0_median_hz"] for item in words if item["f0_median_hz"]], dtype=float)
    energy_values = np.array([item["energy_db"] for item in words if item["energy_db"] is not None], dtype=float)
    duration_values = np.array([item["duration"] for item in words], dtype=float)
    f0_center = float(np.median(f0_values)) if f0_values.size else 100.0
    f0_scale = float(np.std(f0_values)) or 1.0
    energy_center = float(np.median(energy_values)) if energy_values.size else -30.0
    energy_scale = float(np.std(energy_values)) or 1.0
    duration_center = float(np.median(duration_values))
    duration_scale = float(np.std(duration_values)) or 1.0
    for item in words:
        f0z = ((item["f0_median_hz"] or f0_center) - f0_center) / f0_scale
        ez = ((item["energy_db"] if item["energy_db"] is not None else energy_center) - energy_center) / energy_scale
        dz = (item["duration"] - duration_center) / duration_scale
        item["prominence"] = round(float(0.45 * ez + 0.35 * f0z + 0.20 * dz), 4)
    ordered = sorted(words, key=lambda item: item["prominence"], reverse=True)
    for rank, item in enumerate(ordered):
        item["stress"] = "primary" if rank < max(1, len(ordered) * 0.25) else "secondary" if rank < max(2, len(ordered) * 0.55) else "weak"
    print(json.dumps({
        "method": "wav2vec2-ctc-forced-align",
        "model": str(model_dir),
        "characters": len(chars),
        "words": words,
        "primary_count": sum(1 for item in words if item["stress"] == "primary"),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
