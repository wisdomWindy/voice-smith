import json
import sys

import torch
import torchaudio


def main() -> int:
    path = sys.argv[1]
    wav, sr = torchaudio.load(path)
    if wav.shape[0] > 1:
        wav = wav.mean(dim=0, keepdim=True)
    if sr != 16000:
        wav = torchaudio.functional.resample(wav, sr, 16000)
    model = torchaudio.pipelines.SQUIM_OBJECTIVE.get_model()
    chunk = 30 * 16000
    totals = []
    with torch.inference_mode():
        for start in range(0, wav.shape[1], chunk):
            piece = wav[:, start:start + chunk]
            if piece.shape[1] < 1600:
                continue
            values = model(piece)
            counts = piece.shape[1] / 16000
            totals.append((float(values[0]), float(values[1]), float(values[2]), counts))
    if not totals:
        raise ValueError("no usable audio chunks")
    total_weight = sum(item[3] for item in totals)
    pesq = sum(item[0] * item[3] for item in totals) / total_weight
    stoi = sum(item[1] * item[3] for item in totals) / total_weight
    si_sdr = sum(item[2] * item[3] for item in totals) / total_weight
    stoi = max(0.0, min(1.0, stoi))
    naturalness = max(0.0, min(1.0, (min(5.0, max(0.0, pesq)) / 5.0 + stoi + (max(-20.0, min(20.0, si_sdr)) + 20.0) / 40.0) / 3.0))
    print(json.dumps({
        "pesq": round(pesq, 4),
        "stoi": round(stoi, 4),
        "si_sdr": round(si_sdr, 4),
        "naturalness": round(naturalness, 4),
        "chunks": len(totals),
        "chunk_seconds": 30,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
