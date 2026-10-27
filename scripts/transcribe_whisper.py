"""Transcriber v2: Whisper tiếng Việt (faster-whisper / CTranslate2) chạy local, chất lượng cao hơn Parakeet
trên footage ồn, nhiều người nói.

Dùng (qua CLI của VlogKit):
    vlog transcribe2 <thư mục hoặc file> [...] [--model phowhisper|erax] [--clips a,b] [--force] [--no-denoise]

- Model mặc định: PhoWhisper-large (VinAI, tinh chỉnh tiếng Việt). `--model erax`: EraX-WoW-Turbo (nhanh hơn ~3×).
- VAD (Silero) bỏ đoạn không có giọng nói, giảm "ảo giác" chữ khi chỉ có tiếng gió hoặc nhạc.
- Lọc ồn nhẹ bằng ffmpeg (highpass + afftdn + dynaudnorm) trước khi nhận dạng. Tắt bằng `--no-denoise`.
- Glossary: nếu có `Edit/glossary.txt` (tên người, địa danh, mỗi dòng một mục) thì đưa vào initial_prompt.
- Output: `Transcripts/whisper/<thư mục>__<clip>.json` cùng schema với transcriber Parakeet
  (`segments[{start,end,text}]`, `words[{start,end,word,prob}]`) + `.srt` + `_ALL_TRANSCRIPTS.md`.
  Giữ nguyên transcript Parakeet để so sánh.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
MODELS = Path(os.environ.get("VLOGKIT_MODELS", KIT / "models"))
MODEL_DIRS = {"phowhisper": MODELS / "phowhisper-large-ct2", "erax": MODELS / "erax-wow-turbo-ct2"}
MODEL_REPOS = {"phowhisper": "thoaibuiic/PhoWhisper-large-ct2", "erax": "erax-ai/EraX-WoW-Turbo-V1.1-CT2"}
MEDIA_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".mts", ".avi", ".wav", ".mp3", ".m4a", ".flac", ".aac"}
DENOISE = "highpass=f=90,lowpass=f=7500,afftdn=nf=-25,dynaudnorm=f=200:g=11"

sys.path.insert(0, str(Path(__file__).parent))
from transcribe import build_summary, fmt_ts, write_srt  # noqa: E402  dùng chung định dạng output


def has_audio(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0",
                        str(path)], capture_output=True, text=True)
    return bool(r.stdout.strip())


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def load(model_name):
    from faster_whisper import WhisperModel
    d = MODEL_DIRS[model_name]
    if not (d / "model.bin").exists():
        from huggingface_hub import snapshot_download
        snapshot_download(MODEL_REPOS[model_name], local_dir=str(d))
    device = "cuda" if os.environ.get("VLOGKIT_DEVICE") == "cuda" else "cpu"
    return WhisperModel(str(d), device=device, compute_type="int8" if device == "cpu" else "float16",
                        cpu_threads=os.cpu_count() or 4)


def transcribe_file(model, src, prompt, denoise):
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "a.wav")
        af = ["-af", DENOISE] if denoise else []
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", *af, "-ac", "1", "-ar", "16000", wav], check=True)
        segs, _ = model.transcribe(wav, language="vi", beam_size=5, word_timestamps=True, vad_filter=True,
                                   vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 200},
                                   initial_prompt=prompt or None, condition_on_previous_text=False,
                                   no_speech_threshold=0.6, log_prob_threshold=-1.0, compression_ratio_threshold=2.2)
        segments, words = [], []
        for s in segs:
            text = s.text.strip()
            if not text:
                continue
            segments.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": text,
                             "avg_logprob": round(s.avg_logprob, 3), "no_speech_prob": round(s.no_speech_prob, 3)})
            for w in s.words or []:
                words.append({"start": round(w.start, 2), "end": round(w.end, 2), "word": w.word.strip(),
                              "prob": round(w.probability, 3)})
    return segments, words


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--model", choices=MODEL_DIRS, default="phowhisper")
    ap.add_argument("--clips", default="", help="chỉ làm các clip có tên chứa một trong các chuỗi (phân cách bằng dấu phẩy)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-denoise", action="store_true")
    ap.add_argument("--prompt", default=None, help="initial prompt; mặc định đọc Edit/glossary.txt")
    args = ap.parse_args()

    files = []
    for inp in args.inputs:
        p = Path(inp).resolve()
        if p.is_dir():
            files += [(f, Path(p.name) / f.relative_to(p)) for f in sorted(p.rglob("*")) if f.suffix.lower() in MEDIA_EXT]
        elif p.suffix.lower() in MEDIA_EXT:
            files.append((p, Path(p.parent.name) / p.name))
    keys = [k.strip() for k in args.clips.split(",") if k.strip()]
    if keys:
        files = [x for x in files if any(k in x[0].name for k in keys)]
    if not files:
        sys.exit("Không tìm thấy file video/audio nào.")

    proj = Path(args.inputs[0]).resolve().parent
    out_dir = Path(args.out) if args.out else proj / "Transcripts" / "whisper"
    out_dir.mkdir(parents=True, exist_ok=True)
    prompt = args.prompt
    gl = proj / "Edit" / "glossary.txt"
    if prompt is None and gl.exists():
        terms = [t.strip() for t in gl.read_text(encoding="utf-8").splitlines() if t.strip() and not t.startswith("#")]
        prompt = "Vlog du lịch. " + ", ".join(terms) + "."
    print(f"{len(files)} file → {out_dir} | model {args.model} | prompt: {prompt}")

    model = None
    for i, (f, rel) in enumerate(files, 1):
        stem = "__".join(rel.with_suffix("").parts)
        jpath = out_dir / f"{stem}.json"
        if jpath.exists() and not args.force:
            print(f"[{i}/{len(files)}] bỏ qua (đã có): {rel}")
            continue
        t0 = time.time()
        dur = duration(f)
        segments, words = [], []
        if has_audio(f):
            model = model or load(args.model)
            segments, words = transcribe_file(model, f, prompt, not args.no_denoise)
        data = {"source": str(rel), "path": str(f), "duration": dur, "model": MODEL_REPOS[args.model],
                "engine": "faster-whisper", "segments": segments, "words": words}
        jpath.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        write_srt(segments, out_dir / f"{stem}.srt")
        print(f"[{i}/{len(files)}] {rel}  {dur:.0f}s audio → {time.time() - t0:.0f}s, {len(segments)} câu", flush=True)
    build_summary(out_dir)
    print("Xong. Tổng hợp:", out_dir / "_ALL_TRANSCRIPTS.md")


if __name__ == "__main__":
    main()
