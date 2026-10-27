"""Reviewer: kiểm tra kỹ thuật + nhịp của một bản dựng trước khi đưa người dùng xem.

Dùng (qua CLI của VlogKit, trong thư mục project):
    vlog review                      # kiểm Edit/rough_cut.mp4
    vlog review Export/abc_4K.mp4

Ghi Edit/_review/<tên>.md + contact sheet (1 khung / 5 s) để Claude xem bằng mắt:
- Thông số: độ phân giải, fps, thời lượng, loudness (I, LRA, true peak).
- Đoạn im lặng > 1.5 s, khung đen > 0.5 s.
- Theo EDL: đoạn nào > 20 s không đổi hình, câu nói có bị cắt cụt đầu/cuối (từ đầu/cuối nằm sát mép cut).
"""
import json
import re
import subprocess
import sys
from pathlib import Path

FONT = "C\\:/Windows/Fonts/arial.ttf"


def ff(args):
    return subprocess.run(["ffmpeg", "-hide_banner", *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace").stderr


def main():
    proj = Path(".").resolve()
    video = Path(sys.argv[1]) if len(sys.argv) > 1 else proj / "Edit" / "rough_cut.mp4"
    out_dir = proj / "Edit" / "_review"
    out_dir.mkdir(parents=True, exist_ok=True)
    name = video.stem
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                      "stream=codec_type,width,height,r_frame_rate:format=duration", "-of", "json", str(video)],
                                     capture_output=True, text=True).stdout)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    dur = float(info["format"]["duration"])

    sheet = out_dir / f"{name}_sheet.jpg"
    n = int(dur // 5) + 1
    cols = 10
    ff(["-y", "-i", str(video), "-vf", f"fps=1/5,scale=288:-1,drawtext=fontfile='{FONT}':text='%{{pts\\:hms}}':x=4:y=4:"
        f"fontsize=16:fontcolor=yellow:box=1:boxcolor=black@0.6,tile={cols}x{(n + cols - 1) // cols}", "-frames:v", "1",
        "-q:v", "5", str(sheet)])

    loud = ff(["-i", str(video), "-af", "ebur128=peak=true", "-f", "null", "-"])
    I = re.findall(r"I:\s+(-?[\d.]+) LUFS", loud)
    LRA = re.findall(r"LRA:\s+([\d.]+) LU", loud)
    TP = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", loud)
    sil = re.findall(r"silence_start: ([\d.]+)[\s\S]*?silence_duration: ([\d.]+)",
                     ff(["-i", str(video), "-af", "silencedetect=n=-45dB:d=1.5", "-f", "null", "-"]))
    blk = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)",
                     ff(["-i", str(video), "-vf", "blackdetect=d=0.5:pix_th=0.08", "-an", "-f", "null", "-"]))

    lines = [f"# Review: {video.name}", "",
             f"- {v['width']}×{v['height']} @ {v['r_frame_rate']}, {dur / 60:.2f} phút",
             f"- Loudness: I = {I[-1] if I else '?'} LUFS (mục tiêu -14), LRA = {LRA[-1] if LRA else '?'} LU, true peak = {TP[-1] if TP else '?'} dBFS",
             f"- Contact sheet: `{sheet.relative_to(proj)}` (1 khung / 5 s)", "",
             "## Im lặng > 1.5 s", *(f"- {float(s):.1f}s, dài {float(d):.1f}s" for s, d in sil[:30]), "",
             "## Khung đen > 0.5 s", *(f"- {float(a):.1f}–{float(b):.1f}s" for a, b in blk[:30]), ""]

    edl_path = proj / "Edit" / "edl.json"
    if edl_path.exists() and video.parent.name in ("Edit", "Export"):
        edl = json.loads(edl_path.read_text(encoding="utf-8"))
        t, long_, clipped = 0.0, [], []
        for seg in edl["video"]:
            d = (seg["out"] - seg["in"]) / seg.get("speed", 1.0) + seg.get("freeze", 0)
            if d > 20:
                long_.append(f"- {seg['id']} @ {t:.0f}s dài {d:.0f}s: {seg.get('note', '')}")
            stem = Path(seg["src"]).with_suffix("").as_posix().replace("/", "__")
            for tdir in (proj / "Transcripts" / "whisper", proj / "Transcripts"):
                f = tdir / f"{stem}.json"
                if f.exists():
                    words = json.loads(f.read_text(encoding="utf-8"))["words"]
                    cut_in = any(w["start"] < seg["in"] < w["end"] - 0.08 for w in words)
                    cut_out = any(w["start"] + 0.08 < seg["out"] < w["end"] for w in words)
                    if cut_in or cut_out:
                        clipped.append(f"- {seg['id']} @ {t:.0f}s: cắt ngang từ ở {'đầu' if cut_in else ''}{' và ' if cut_in and cut_out else ''}{'cuối' if cut_out else ''} — {seg.get('note', '')}")
                    break
            t += d
        lines += ["## Đoạn > 20 s (cân nhắc chia nhỏ / chèn B-roll)", *long_, "",
                  "## Cắt ngang giữa một từ (nới in/out ~0.15 s)", *clipped, ""]

    report = out_dir / f"{name}.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:6]))
    print(f"→ {report}")


if __name__ == "__main__":
    main()
