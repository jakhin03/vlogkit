"""Sound designer: tạo sound effect / ambience từ mô tả bằng tiếng Anh, chạy local (GPU NVIDIA nếu có, không thì CPU).

Dùng (qua CLI của VlogKit):
    vlog sfx "soft whoosh transition, airy" --seconds 2 --n 3 --out <thư mục>

Model:
    audioldm2     cvssp/audioldm2 (mặc định; 16 kHz mono, không cần đăng nhập; license phi thương mại)
    stable-audio  stabilityai/stable-audio-open-1.0 (44.1 kHz stereo, chất lượng tốt hơn, miễn phí;
                  cần tài khoản Hugging Face: bấm Agree trên trang model + `hf auth login` một lần)
"""
import argparse
import os
import re
import time
from pathlib import Path

import soundfile as sf
import torch

KIT = Path(__file__).resolve().parents[1]
MODELS = {"stable-audio": "stabilityai/stable-audio-open-1.0", "audioldm2": "cvssp/audioldm2"}
DEVICE = os.environ.get("VLOGKIT_DEVICE") or ("cuda" if torch.cuda.is_available() else "cpu")
DTYPE = torch.float16 if DEVICE == "cuda" else torch.float32


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt")
    ap.add_argument("--seconds", type=float, default=3.0)
    ap.add_argument("--n", type=int, default=1, help="số biến thể")
    ap.add_argument("--model", choices=MODELS, default="audioldm2")
    ap.add_argument("--steps", type=int, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--negative", default="low quality, distorted, noise, music")
    ap.add_argument("--out", default=str(KIT / "sfx-library" / "generated"))
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    seed = args.seed if args.seed is not None else int(time.time()) % 100000
    gen = torch.Generator(DEVICE).manual_seed(seed)
    t0 = time.time()

    if args.model == "stable-audio":
        from diffusers import StableAudioPipeline
        pipe = StableAudioPipeline.from_pretrained(MODELS["stable-audio"], torch_dtype=DTYPE).to(DEVICE)
        audios = pipe(args.prompt, negative_prompt=args.negative, num_inference_steps=args.steps or 100,
                      audio_end_in_s=min(args.seconds, 47.0), num_waveforms_per_prompt=args.n,
                      generator=gen).audios
        sr = pipe.vae.sampling_rate
        waves = [a.T.float().cpu().numpy() for a in audios]  # (samples, channels)
        n_samples = int(args.seconds * sr)
        waves = [w[:n_samples] for w in waves]
    else:
        from diffusers import AudioLDM2Pipeline
        pipe = AudioLDM2Pipeline.from_pretrained(MODELS["audioldm2"], torch_dtype=DTYPE).to(DEVICE)
        audios = pipe(args.prompt, negative_prompt=args.negative, num_inference_steps=args.steps or 100,
                      audio_length_in_s=max(args.seconds, 2.5), num_waveforms_per_prompt=args.n,
                      generator=gen).audios
        sr = 16000
        waves = list(audios)

    for i, w in enumerate(waves, 1):
        path = out_dir / f"{slug(args.prompt)}_{seed}_{i}.wav"
        sf.write(path, w, sr)
        print(path)
    print(f"Xong trong {time.time() - t0:.0f}s (seed {seed}, {DEVICE})")


if __name__ == "__main__":
    main()
