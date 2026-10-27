"""Phụ đề theo timeline: lấy word timestamps trong transcript, ánh xạ qua Edit/edl.json -> Edit/subs.auto.srt.

Dùng (qua CLI của VlogKit, chạy trong thư mục project):
    vlog subs                # tạo Edit/subs.auto.srt; nếu chưa có Edit/subs.srt thì copy sang làm bản để sửa
    vlog subs --force        # ghi đè cả Edit/subs.srt (mất các chỉnh sửa tay)

Quy ước trong EDL (mục `video` hoặc `audio` kind=dialog):
    "subs": false            không làm phụ đề cho đoạn này (cảnh không thoại, nhạc, timelapse)
    "subs": true             bắt buộc làm phụ đề (mặc định bỏ qua đoạn có audio_gain_db <= -6, vì đó thường là B-roll)
    "subs_text": "..."       dùng câu tự viết thay cho transcript (sửa lỗi nhận dạng, câu đùa, chú thích)
Ưu tiên transcript Whisper (Transcripts/whisper/) rồi mới tới Parakeet (Transcripts/).
Quy trình: vlog subs → mở Edit/subs.srt bằng Subtitle Edit, sửa từng câu → vlog render --subs.
"""
import argparse
import json
import re
import shutil
from pathlib import Path

MAX_CHARS, MAX_DUR, MAX_GAP = 40, 3.2, 0.6


def load_transcript(proj, src, cache={}):
    stem = Path(src).with_suffix("").as_posix().replace("/", "__")
    if stem not in cache:
        cache[stem] = None
        for d in (proj / "Transcripts" / "whisper", proj / "Transcripts"):
            f = d / f"{stem}.json"
            if f.exists():
                cache[stem] = json.loads(f.read_text(encoding="utf-8"))
                break
    return cache[stem]


def lines_from_words(words):
    """Gom từ thành dòng phụ đề ngắn, dễ đọc."""
    lines, cur = [], []
    for w in words:
        text = " ".join(x["word"] for x in cur + [w])
        if cur and (len(text) > MAX_CHARS or w["t0"] - cur[-1]["t1"] > MAX_GAP or w["t1"] - cur[0]["t0"] > MAX_DUR
                    or cur[-1]["word"][-1:] in ".?!"):
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return [{"t0": l[0]["t0"], "t1": max(l[-1]["t1"], l[0]["t0"] + 0.8), "text": " ".join(x["word"] for x in l)} for l in lines]


def load_glossary(proj):
    f = proj / "Edit" / "glossary.txt"
    if not f.exists():
        return []
    terms = [t.strip() for t in f.read_text(encoding="utf-8").splitlines() if t.strip() and not t.startswith("#")]
    return sorted(terms, key=len, reverse=True)


def fix_case(text, glossary):
    """PhoWhisper viết thường toàn bộ: viết hoa tên riêng theo glossary + đầu câu."""
    for term in glossary:
        if any(c.isupper() for c in term):
            text = re.sub(rf"(?<!\w){re.escape(term)}(?!\w)", term, text, flags=re.IGNORECASE)
    return text[:1].upper() + text[1:] if text else text


def ts(t):
    h, r = divmod(max(t, 0), 3600)
    m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s % 1) * 1000)) % 1000:03d}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=".")
    ap.add_argument("--edl", default=None)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    proj = Path(args.project).resolve()
    edl = json.loads(Path(args.edl or proj / "Edit" / "edl.json").read_text(encoding="utf-8"))

    cues, t = [], 0.0
    sources = []  # (src, in, out, at, speed, item)
    for seg in edl["video"]:
        speed = float(seg.get("speed", 1.0))
        d = (float(seg["out"]) - float(seg["in"])) / speed + float(seg.get("freeze", 0))
        sources.append((seg["src"], float(seg["in"]), float(seg["out"]), t, speed, seg))
        t += d
    for a in edl.get("audio", []):
        if a.get("kind") == "dialog":
            sources.append((a["src"], float(a.get("in", 0)), float(a.get("in", 0)) + float(a["duration"]), float(a["at"]), 1.0, a))

    for src, a, b, at, speed, item in sources:
        if item.get("subs") is False or speed > 1.5:
            continue
        # B-roll đã hạ tiếng (thường có nhạc đè) thì mặc định không làm phụ đề, trừ khi ghi rõ "subs": true
        if float(item.get("audio_gain_db", item.get("gain_db", 0))) <= -6 and item.get("subs") is not True:
            continue
        if item.get("subs_text"):
            cues.append({"t0": at, "t1": at + (b - a) / speed, "text": item["subs_text"]})
            continue
        tr = load_transcript(proj, src)
        if not tr:
            continue
        words = [{"word": w["word"], "t0": at + (max(w["start"], a) - a) / speed, "t1": at + (min(w["end"], b) - a) / speed}
                 for w in tr.get("words", []) if w["end"] > a + 0.05 and w["start"] < b - 0.05 and w["word"].strip()]
        cues += lines_from_words(words)

    glossary = load_glossary(proj)
    for c in cues:
        c["text"] = fix_case(c["text"], glossary)
    cues.sort(key=lambda c: c["t0"])
    for i in range(len(cues) - 1):  # không chồng dòng
        cues[i]["t1"] = min(cues[i]["t1"], cues[i + 1]["t0"] - 0.02)
    cues = [c for c in cues if c["t1"] - c["t0"] >= 0.25]  # bỏ dòng quá ngắn sau khi cắt chồng
    out_auto = proj / "Edit" / "subs.auto.srt"
    out_auto.write_text("".join(f"{i}\n{ts(c['t0'])} --> {ts(c['t1'])}\n{c['text']}\n\n" for i, c in enumerate(cues, 1)),
                        encoding="utf-8")
    review = proj / "Edit" / "subs.srt"
    if args.force or not review.exists():
        shutil.copy(out_auto, review)
        print(f"{len(cues)} dòng → {review} (bản để sửa) + {out_auto.name}")
    else:
        print(f"{len(cues)} dòng → {out_auto}. Giữ nguyên {review.name} đã sửa tay (dùng --force để ghi đè).")


if __name__ == "__main__":
    main()
