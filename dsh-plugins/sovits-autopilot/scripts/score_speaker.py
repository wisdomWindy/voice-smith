import json
import sys
from pathlib import Path

import torch
import torchaudio


def main() -> int:
    req = json.loads(sys.argv[1])
    candidate = Path(req["candidate"])
    reference = Path(req["reference"])
    assets = Path(req["assets"])
    engine = Path(req["engine"])
    sys.path.insert(0, str(engine / "eres2net"))
    from ERes2NetV2 import ERes2NetV2
    import kaldi

    checkpoint = assets / "sv" / "pretrained_eres2netv2w24s4ep4.ckpt"
    state = torch.load(checkpoint, map_location="cpu", weights_only=False)
    model = ERes2NetV2(baseWidth=24, scale=4, expansion=4)
    model.load_state_dict(state)
    model.eval()

    def embed(path: Path):
        wav, sr = torchaudio.load(str(path))
        if wav.shape[0] > 1:
            wav = wav.mean(dim=0, keepdim=True)
        if sr != 16000:
            wav = torchaudio.functional.resample(wav, sr, 16000)
        feat = kaldi.fbank(wav, num_mel_bins=80, sample_frequency=16000, dither=0)
        with torch.no_grad():
            return model.forward3(feat.unsqueeze(0)).squeeze(0)

    a = embed(candidate)
    b = embed(reference)
    similarity = torch.nn.functional.cosine_similarity(a, b, dim=0).item()
    print(json.dumps({"speaker_similarity": round(float(similarity), 4)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
