"""Transcriber: Parakeet CTC 0.6B Vietnamese (NVIDIA NeMo), chạy local (GPU NVIDIA nếu có, không thì CPU).

Dùng:
    vlog transcribe <thư mục hoặc file> [...] [--out DIR] [--force] [--no-lm]

Mỗi clip sinh ra trong thư mục --out (mặc định: <thư mục dự án>\\Transcripts):
    <clip>.json  - segment + word timestamps (giây, tính từ đầu clip)
    <clip>.srt   - phụ đề
và một file tổng hợp _ALL_TRANSCRIPTS.md để Claude đọc khi lên kịch bản dựng.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

MODEL_ID = "nvidia/parakeet-ctc-0.6b-Vietnamese"
KIT = Path(__file__).resolve().parents[1]
MODELS = Path(os.environ.get("VLOGKIT_MODELS", KIT / "models"))
MODEL_FILE = MODELS / "parakeet-ctc-0.6b-vi.nemo"
LM_FILE = MODELS / "lm_4gram_wiki_traintext_4x_vi_en_dict_newStyleTone_PnC_vi_en_2.0.bin"
LEX_FILE = LM_FILE.with_name(LM_FILE.stem + "_filtered.lexicon")
FRAME_SEC = 0.08  # FastConformer: subsampling 8× của bước 10 ms
PUNCT = {".", ",", "?", "!"}
MAX_PIECE_GAP = 5  # frame (0.4 s): sub-word cách xa hơn thì coi là từ mới
LM_ALPHA, LM_BETA = 0.3, 1.0  # beta cao hơn model card (0.5) để LM bớt bỏ từ trên audio ồn
MEDIA_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".mts", ".avi", ".wav", ".mp3", ".m4a", ".flac", ".aac"}
SR = 16000
CHUNK_MIN, CHUNK_MAX = 20, 30  # giây


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def has_audio(path):
    r = run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(path)])
    return bool(r.stdout.strip())


def duration(path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)])
    return float(r.stdout.strip() or 0)


def extract_chunks(src, tmpdir):
    """Tách audio mono 16 kHz rồi cắt thành đoạn CHUNK_MIN–CHUNK_MAX giây tại chỗ im lặng nhất.

    Model nhận dạng kém hẳn khi đưa vào đoạn dài (300 s gần như không ra chữ), nên phải cắt ngắn.
    Trả về [(audio_float32, offset_giây)].
    """
    import numpy as np
    import soundfile as sf

    wav = os.path.join(tmpdir, "audio.wav")
    run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", str(SR), wav])
    audio, _ = sf.read(wav, dtype="float32")
    hop = SR // 10  # năng lượng theo từng khung 100 ms
    energy = np.array([np.mean(audio[i:i + hop] ** 2) for i in range(0, len(audio), hop)])
    chunks, pos = [], 0
    while len(audio) - pos > CHUNK_MAX * SR:
        lo, hi = (pos + CHUNK_MIN * SR) // hop, (pos + CHUNK_MAX * SR) // hop
        cut = (lo + int(np.argmin(energy[lo:hi]))) * hop
        chunks.append((audio[pos:cut], pos / SR))
        pos = cut
    chunks.append((audio[pos:], pos / SR))
    return chunks


def fmt_ts(sec, srt=False):
    h, rem = divmod(max(sec, 0), 3600)
    m, s = divmod(rem, 60)
    if srt:
        return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s % 1) * 1000):03d}"
    return f"{int(h):02d}:{int(m):02d}:{s:05.2f}"


DEVICE = "cpu"


def device():
    import torch
    return os.environ.get("VLOGKIT_DEVICE") or ("cuda" if torch.cuda.is_available() else "cpu")


def load_model(use_lm=True):
    """Trả về (model, decoder). decoder = beam search + KenLM 4-gram tiếng Việt, hoặc None."""
    import nemo.collections.asr as nemo_asr
    global DEVICE
    DEVICE = device()
    if not MODEL_FILE.exists():
        from huggingface_hub import hf_hub_download
        hf_hub_download(MODEL_ID, MODEL_FILE.name, local_dir=str(MODEL_FILE.parent))
    model = nemo_asr.models.ASRModel.restore_from(str(MODEL_FILE), map_location=DEVICE)
    model.eval()
    decoder = None
    if use_lm and LM_FILE.exists():
        from pyctcdecode import build_ctcdecoder
        labels = [model.tokenizer.ids_to_tokens([i])[0] for i in range(model.tokenizer.vocab_size)] + [""]
        unigrams = [line.split(" ", 1)[0] for line in open(LEX_FILE, encoding="utf-8")]
        decoder = build_ctcdecoder(labels, kenlm_model_path=str(LM_FILE), unigrams=unigrams, alpha=LM_ALPHA, beta=LM_BETA)
    return model, decoder


def greedy_words(model, logits):
    """Greedy CTC → danh sách từ kèm frame bắt đầu/kết thúc (timestamp chính xác hơn beam search)."""
    blank = logits.shape[1] - 1
    ids = logits.argmax(-1)
    words, prev = [], blank
    for f, t in enumerate(ids):
        t = int(t)
        if t != blank and t != prev:
            piece = model.tokenizer.ids_to_tokens([t])[0]
            text = piece.replace("▁", "")
            if words and text in PUNCT:
                words[-1]["word"] += text  # dấu câu thường bắn muộn, không kéo dài thời điểm kết thúc
            elif not piece.startswith("▁") and len(words) == 1 and words[0]["f0"] <= 1 and words[0]["f1"] <= 2:
                # CTC hay bắn token đầu tiên ở frame 0 dù từ bắt đầu muộn hơn: dời từ đó về đúng chỗ
                words[0]["word"] += text
                words[0]["f0"], words[0]["f1"] = f, f + 1
            elif piece.startswith("▁") or not words or f - words[-1]["f1"] > MAX_PIECE_GAP:
                words.append({"word": text, "f0": f, "f1": f + 1})
            else:
                words[-1]["word"] += text
                words[-1]["f1"] = f + 1
        prev = t
    if len(words) > 1 and words[0]["f0"] <= 1 and words[1]["f0"] - words[0]["f1"] > MAX_PIECE_GAP:
        words[0]["f0"], words[0]["f1"] = max(0, words[1]["f0"] - 3), words[1]["f0"]
    return [w for w in words if w["word"]]


def group_words(words, max_gap=0.7, max_len=8.0):
    """Gom từ thành câu ngắn: ngắt khi im lặng > max_gap, gặp dấu câu, hoặc câu dài > max_len giây."""
    groups, cur = [], []
    for w in words:
        if cur and ((w["f0"] - cur[-1]["f1"]) * FRAME_SEC > max_gap or (w["f0"] - cur[0]["f0"]) * FRAME_SEC > max_len
                    or cur[-1]["word"][-1:] in ".?!"):
            groups.append(cur)
            cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    return groups


def transcribe_file(model, decoder, src):
    import numpy as np
    import torch

    segments, words = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for audio, offset in extract_chunks(src, tmp):
            if audio.size < 1600:
                continue
            with torch.inference_mode():
                lp, ln, _ = model.forward(input_signal=torch.from_numpy(audio)[None].to(DEVICE),
                                          input_signal_length=torch.tensor([len(audio)], device=DEVICE))
            logits = lp[0, : ln[0]].float().cpu().numpy()
            groups = group_words(greedy_words(model, logits))
            # Beam search + LM trên cả đoạn (đủ ngữ cảnh), rồi gán từng từ LM vào câu greedy gần nhất theo frame
            lm_words = [[] for _ in groups]
            if decoder is not None and groups:
                for word, (s, e) in decoder.decode_beams(np.ascontiguousarray(logits), beam_width=64)[0][2]:
                    mid = (s + e) / 2
                    k = min(range(len(groups)), key=lambda j: max(groups[j][0]["f0"] - mid, mid - groups[j][-1]["f1"], 0))
                    lm_words[k].append(word)
            for g, lw in zip(groups, lm_words):
                f0, f1 = g[0]["f0"], g[-1]["f1"]
                raw = " ".join(w["word"] for w in g)
                text = " ".join(lw).replace(" .", ".").replace(" ,", ",").replace(" ?", "?").replace(" !", "!").lstrip(" ,.?!")
                if not any(c.isalnum() for c in text):
                    text = raw
                seg = {"start": round(offset + f0 * FRAME_SEC, 2), "end": round(offset + f1 * FRAME_SEC, 2), "text": text}
                if text != raw:
                    seg["raw"] = raw
                if any(c.isalnum() for c in raw):
                    segments.append(seg)
                words += [{"start": round(offset + w["f0"] * FRAME_SEC, 2), "end": round(offset + w["f1"] * FRAME_SEC, 2),
                           "word": w["word"]} for w in g]
    return segments, words


def write_srt(segments, path):
    with open(path, "w", encoding="utf-8") as f:
        for i, s in enumerate(segments, 1):
            f.write(f"{i}\n{fmt_ts(s['start'], True)} --> {fmt_ts(s['end'], True)}\n{s['text']}\n\n")


def build_summary(out_dir):
    lines = ["# Transcripts — tổng hợp", "", "Định dạng: `[bắt đầu → kết thúc]` tính theo thời gian trong clip gốc.", ""]
    for j in sorted(Path(out_dir).glob("*.json")):
        data = json.loads(j.read_text(encoding="utf-8"))
        lines.append(f"## {data['source']}")
        lines.append(f"_Thời lượng: {fmt_ts(data['duration'])}_")
        lines.append("")
        if not data["segments"]:
            lines.append("_(không có lời thoại / không có audio)_")
        for s in data["segments"]:
            lines.append(f"- `[{fmt_ts(s['start'])} → {fmt_ts(s['end'])}]` {s['text']}")
            if "raw" in s:
                lines.append(f"  - _thô: {s['raw']}_")
        lines.append("")
    (Path(out_dir) / "_ALL_TRANSCRIPTS.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--out", default=None)
    ap.add_argument("--force", action="store_true", help="làm lại cả clip đã có transcript")
    ap.add_argument("--no-lm", action="store_true", help="tắt language model, chỉ dùng greedy")
    args = ap.parse_args()

    files = []  # (file, đường dẫn tương đối dùng để đặt tên output)
    for inp in args.inputs:
        p = Path(inp).resolve()
        if p.is_dir():
            files += [(f, Path(p.name) / f.relative_to(p)) for f in sorted(p.rglob("*"))
                      if f.suffix.lower() in MEDIA_EXT and not f.name.startswith(".")]
        elif p.suffix.lower() in MEDIA_EXT:
            files.append((p, Path(p.parent.name) / p.name))
    if not files:
        sys.exit("Không tìm thấy file video/audio nào.")

    out_dir = Path(args.out) if args.out else Path(args.inputs[0]).resolve().parent / "Transcripts"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"{len(files)} file → {out_dir}")

    model = decoder = None
    for i, (f, rel) in enumerate(files, 1):
        stem = "__".join(rel.with_suffix("").parts)
        jpath = out_dir / f"{stem}.json"
        if jpath.exists() and not args.force:
            print(f"[{i}/{len(files)}] bỏ qua (đã có): {rel}")
            continue
        print(f"[{i}/{len(files)}] {rel}", flush=True)
        dur = duration(f)
        segments, words = [], []
        if has_audio(f):
            if model is None:
                model, decoder = load_model(use_lm=not args.no_lm)
                print("  LM 4-gram:", "bật" if decoder else "tắt", flush=True)
            segments, words = transcribe_file(model, decoder, f)
        data = {"source": str(rel), "path": str(f), "duration": dur, "model": MODEL_ID,
                "lm": bool(decoder), "segments": segments, "words": words}
        jpath.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        write_srt(segments, out_dir / f"{stem}.srt")
        build_summary(out_dir)
    build_summary(out_dir)
    print("Xong. Tổng hợp:", out_dir / "_ALL_TRANSCRIPTS.md")


if __name__ == "__main__":
    main()
