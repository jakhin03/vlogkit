"""Finisher: render Edit/edl.json thành video bằng ffmpeg.

Dùng (qua CLI của VlogKit, chạy trong thư mục project):
    vlog render                      # proxy 1080p nhanh -> Edit/rough_cut.mp4
    vlog render --final              # 4K HEVC 10-bit + loudnorm -> Export/<slug>_4K.mp4
    vlog render --vertical           # bản dọc 9:16 (Shorts), dùng edl_shorts.json nếu có
    vlog render --subs               # đốt phụ đề Edit/subs.srt (font Be Vietnam Pro) — kết hợp được với --final

Trường hỗ trợ trên mục `video`: in, out, speed, punch_in (1.1–1.3 = zoom che jump cut / nhấn mạnh),
freeze (giây dừng hình cuối đoạn, để chèn chữ/meme), grade (filter ffmpeg chỉnh màu, ghi đè `timeline.grade`),
audio_gain_db, transition_in/out ("fade"), crop_x (bản dọc).

Cách làm:
  1. Mỗi mục `video` được render thành một đoạn trung gian cùng định dạng, cache theo hash
     (Edit/.cache/<profile>/). Sửa EDL thì chỉ render lại các đoạn đã đổi.
  2. Nối các đoạn bằng concat demuxer, không encode lại.
  3. Mix audio (thoại + nhạc có ducking + SFX) -> loudnorm 2 lượt về -14 LUFS.
  4. Pass cuối: overlay (`overlays`, ProRes alpha) + phụ đề, ghép audio.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]

PROFILES = {
    "proxy": {"w": 1920, "h": 1080, "fps": "30000/1001", "pix": "yuv420p",
              "venc": ["-c:v", "libx264", "-crf", "20", "-preset", "veryfast"]},
    "final": {"w": 3840, "h": 2160, "fps": None, "pix": "yuv420p10le", "venc": None},  # venc lấy từ config.json
    "vertical": {"w": 1080, "h": 1920, "fps": "30000/1001", "pix": "yuv420p",
                 "venc": ["-c:v", "libx264", "-crf", "19", "-preset", "medium"]},
}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"ffmpeg lỗi:\n{' '.join(map(str, cmd))}\n{r.stderr[-2000:]}")
    return r.stdout


def probe(path):
    return json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]))


def final_encoder():
    cfg = json.loads((KIT / "config.json").read_text(encoding="utf-8")) if (KIT / "config.json").exists() else {}
    args = (cfg.get("encoderArgs") or "-c:v libx265 -crf 18 -preset medium").split()
    if "hevc_qsv" in args:
        args += ["-profile:v", "main10"]
    return args


def seg_duration(seg):
    """Thời lượng trên timeline của một mục video (kể cả freeze ở cuối)."""
    return (float(seg["out"]) - float(seg["in"])) / float(seg.get("speed", 1.0)) + float(seg.get("freeze", 0))


def render_segment(proj, seg, prof, cache, grade_default=""):
    """Một mục video -> đoạn trung gian chuẩn hoá. Trả về đường dẫn."""
    src = proj / seg["src"]
    speed = float(seg.get("speed", 1.0))
    punch = float(seg.get("punch_in", 1.0))
    gain = float(seg.get("audio_gain_db", 0))
    fade = seg.get("transition_in") == "fade", seg.get("transition_out") == "fade"
    crop_x = float(seg.get("crop_x", 0.5))  # vị trí khung crop ngang khi làm bản dọc (0 = trái, 1 = phải)
    freeze = float(seg.get("freeze", 0))    # giây dừng hình ở cuối đoạn (để chèn chữ/meme)
    grade = seg.get("grade", grade_default)  # chuỗi filter ffmpeg chỉnh màu, "" = không chỉnh
    key = json.dumps([str(src), seg["in"], seg["out"], speed, punch, gain, fade, crop_x, freeze, grade, prof,
                      src.stat().st_mtime], sort_keys=True, default=str)
    out = cache / (hashlib.sha1(key.encode()).hexdigest()[:16] + ".mp4")
    if out.exists():
        return out

    p = PROFILES[prof]
    dur_in = float(seg["out"]) - float(seg["in"])
    dur_out = dur_in / speed + freeze
    info = probe(src)
    has_audio = any(s["codec_type"] == "audio" for s in info["streams"])
    fps = p["fps"] or "60000/1001"

    W, H = p["w"], p["h"]
    if prof == "vertical":
        # Crop 9:16 từ khung ngang theo crop_x, rồi scale
        vf = [f"crop=ih*9/16:ih:(iw-ih*9/16)*{crop_x}:0"]
    else:
        vf = [f"scale={W}:{H}:force_original_aspect_ratio=decrease", f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black"]
    if punch > 1.0:
        vf.append(f"crop=iw/{punch}:ih/{punch}")
    vf += [f"scale={W}:{H}:flags=lanczos", "setsar=1"]
    if grade:
        vf.append(grade)
    vf += [f"setpts=(PTS-STARTPTS)/{speed}", f"fps={fps}", f"format={p['pix']}"]
    if freeze:
        vf.append(f"tpad=stop_mode=clone:stop_duration={freeze}")
    if fade[0]:
        vf.append("fade=t=in:st=0:d=0.4")
    if fade[1]:
        vf.append(f"fade=t=out:st={max(dur_out - 0.4, 0):.3f}:d=0.4")

    af = ["aresample=48000", "aformat=channel_layouts=stereo"]
    if speed != 1.0:
        af.append(f"atempo={max(speed, 0.5)}" if speed >= 0.5 else "volume=0")
    if freeze:
        af.append(f"apad=pad_dur={freeze}")
    af += [f"volume={gain}dB", "afade=t=in:st=0:d=0.05", f"afade=t=out:st={max(dur_out - 0.05, 0):.3f}:d=0.05"]

    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{float(seg['in']):.3f}", "-t", f"{dur_in:.3f}", "-i", str(src)]
    if not has_audio:
        cmd += ["-f", "lavfi", "-t", f"{dur_out:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-vf", ",".join(vf), "-af", ",".join(af), "-map", "0:v:0", "-map", "0:a:0" if has_audio else "1:a:0",
            "-t", f"{dur_out:.3f}"]
    cmd += (p["venc"] or final_encoder()) + ["-c:a", "aac", "-b:a", "256k", "-ar", "48000", str(out)]
    run(cmd)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--edl", default=None)
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--vertical", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--project", default=".")
    ap.add_argument("--subs", nargs="?", const="Edit/subs.srt", default=None,
                    help="đốt phụ đề vào hình (mặc định Edit/subs.srt, hoặc trường `subtitles` trong EDL)")
    args = ap.parse_args()

    proj = Path(args.project).resolve()
    prof = "final" if args.final else "vertical" if args.vertical else "proxy"
    edl_path = Path(args.edl) if args.edl else proj / "Edit" / ("edl_shorts.json" if args.vertical and (proj / "Edit/edl_shorts.json").exists() else "edl.json")
    edl = json.loads(edl_path.read_text(encoding="utf-8"))
    meta = json.loads((proj / ".vlogkit.json").read_text(encoding="utf-8")) if (proj / ".vlogkit.json").exists() else {"slug": proj.name}
    cache = proj / "Edit" / ".cache" / prof
    cache.mkdir(parents=True, exist_ok=True)
    grade_default = edl.get("timeline", {}).get("grade", "")

    # 1. Từng đoạn
    segs, t = [], 0.0
    for i, seg in enumerate(edl["video"], 1):
        path = render_segment(proj, seg, prof, cache, grade_default)
        d = seg_duration(seg)
        segs.append(path)
        print(f"[{i}/{len(edl['video'])}] {t:7.2f}s  {seg.get('id', '')}  {seg.get('note', '')[:60]}", flush=True)
        t += d
    total = t

    # 2. Nối
    lst = cache / "concat.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in segs), encoding="utf-8")
    joined = cache / "joined.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])

    # 3. Overlay + mix audio + loudnorm
    default_out = {"proxy": proj / "Edit" / "rough_cut.mp4",
                   "final": proj / "Export" / f"{meta['slug']}_4K.mp4",
                   "vertical": proj / "Export" / f"{meta['slug']}_shorts.mp4"}[prof]
    out = Path(args.out) if args.out else default_out
    out.parent.mkdir(parents=True, exist_ok=True)
    W, H = PROFILES[prof]["w"], PROFILES[prof]["h"]

    # 3a. Mix audio (thoại gốc + nhạc có ducking + SFX) -> mix.wav
    ain, fc, n = ["-i", str(joined)], [], 1
    music, sfx = [], []
    for a in edl.get("audio", []):
        ain += ["-i", str(proj / a["src"])]
        at_ms = int(float(a["at"]) * 1000)
        chain = f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo"
        if a.get("in") is not None:
            chain += f",atrim=start={float(a['in'])}"
        if a.get("duration") is not None:
            chain += f",atrim=duration={float(a['duration'])}"
        chain += f",asetpts=PTS-STARTPTS"
        if a.get("fade_in"):
            chain += f",afade=t=in:st=0:d={a['fade_in']}"
        if a.get("fade_out") and a.get("duration") is not None:
            chain += f",afade=t=out:st={float(a['duration']) - float(a['fade_out'])}:d={a['fade_out']}"
        chain += f",volume={float(a.get('gain_db', 0))}dB,adelay={at_ms}|{at_ms}[a{n}]"
        fc.append(chain)
        (music if a.get("duck_under_dialog") else sfx).append(f"[a{n}]")
        n += 1

    if music or sfx:
        fc.append("[0:a]asplit=2[dlg][sc]")
        if music:
            fc.append(f"{''.join(music)}amix=inputs={len(music)}:normalize=0[mus]")
            fc.append("[mus][sc]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=600[duck]")
        else:
            fc.append("[sc]anullsink")
        parts = ["[dlg]"] + (["[duck]"] if music else []) + sfx
        fc.append(f"{''.join(parts)}amix=inputs={len(parts)}:normalize=0:duration=first[mix]")
    else:
        fc.append("[0:a]anull[mix]")
    mix = cache / "mix.wav"
    run(["ffmpeg", "-v", "error", "-y"] + ain + ["-filter_complex", ";".join(fc), "-map", "[mix]", "-t", f"{total:.3f}",
                                               "-c:a", "pcm_s24le", "-ar", "48000", str(mix)])

    # 3b. Loudnorm 2 lượt: đo rồi chuẩn hoá tuyến tính về -14 LUFS (YouTube)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(mix), "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
    loud = (f"loudnorm=I=-14:TP=-1:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
            f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,"
            "aresample=48000")

    # 3c. Hình: overlay + phụ đề, ghép với audio đã chuẩn hoá
    vin, vfc, vlabel, n = ["-i", str(joined)], [], "0:v", 1
    for ov in edl.get("overlays", []):
        if prof == "vertical" and not ov.get("vertical", False):
            continue
        vin += ["-i", str(proj / ov["src"])]
        at = float(ov["at"])
        vfc.append(f"[{n}:v]scale={W}:{H},setpts=PTS-STARTPTS+{at}/TB[ov{n}]")
        vfc.append(f"[{vlabel}][ov{n}]overlay=eof_action=pass:enable='between(t,{at},{at + float(ov['duration'])})'[v{n}]")
        vlabel, n = f"v{n}", n + 1
    subs = args.subs
    if subs:
        if not (proj / subs).exists():
            sys.exit(f"Không thấy file phụ đề {subs}. Chạy `vlog subs` trước.")
        fonts = (KIT / "fonts").as_posix().replace(":", "\\:")
        size = 13 if prof == "vertical" else 15  # theo hệ toạ độ 288px của libass
        style = (f"FontName=Be Vietnam Pro,FontSize={size},Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,"
                 f"BorderStyle=1,Outline=1.6,Shadow=0.8,MarginV={40 if prof == 'vertical' else 22}")
        vfc.append(f"[{vlabel}]subtitles={Path(subs).as_posix()}:fontsdir='{fonts}':force_style='{style}'[vs]")
        vlabel = "vs"
    vin += ["-i", str(mix)]
    cmd = ["ffmpeg", "-v", "error", "-y"] + vin
    if vfc:
        cmd += ["-filter_complex", ";".join(vfc), "-map", f"[{vlabel}]"]
        cmd += PROFILES[prof]["venc"] or final_encoder()
        cmd += ["-pix_fmt", PROFILES[prof]["pix"]]
    else:
        cmd += ["-map", "0:v", "-c:v", "copy"]
    cmd += ["-map", f"{n}:a", "-af", loud, "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-t", f"{total:.3f}",
            "-movflags", "+faststart", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=proj)
    if r.returncode != 0:
        sys.exit(f"ffmpeg lỗi ở pass cuối:\n{r.stderr[-2000:]}")
    print(f"Xong: {out}  ({total / 60:.1f} phút, {len(segs)} đoạn, loudness gốc {m['input_i']} LUFS → -14)")


if __name__ == "__main__":
    main()
