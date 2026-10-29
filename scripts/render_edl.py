"""Finisher: render Edit/edl.json thành video bằng ffmpeg.

Dùng (qua CLI của VlogKit, chạy trong thư mục project):
    vlog render                      # proxy 1080p nhanh -> Edit/rough_cut.mp4
    vlog render --final              # 4K HEVC 10-bit + loudnorm -> Export/<slug>_4K.mp4
    vlog render --vertical           # bản dọc 9:16 (Shorts), dùng edl_shorts.json nếu có
    vlog render --subs               # đốt phụ đề Edit/subs.srt (font Be Vietnam Pro) — kết hợp được với --final
    vlog render --edl X.json --out Y.mp4   # EDL / file ra tuỳ chọn (dùng để test bản cắt nhỏ)

Trường hỗ trợ trên mục `video`: in, out, speed, punch_in (1.1–1.3 = zoom che jump cut / nhấn mạnh),
freeze (giây dừng hình cuối đoạn, để chèn chữ/meme), grade (filter ffmpeg chỉnh màu, ghi đè `timeline.grade`),
audio_gain_db, transition_in/out ("fade"), crop_x (bản dọc), punch_x/punch_y, và 4 trường nâng cao bên dưới.
Mục `video` cũng có thể là ảnh (jpg/png/heic): đặt "in": 0, "out": <số giây hiển thị>, tuỳ chọn "kenburns"
(mức zoom cuối, mặc định 1.0 = đứng yên; 1.03–1.06 = zoom rất chậm, mượt). Ảnh dọc được đặt giữa trên nền chính nó làm mờ.
  "pan": "fit"|"lr"|"rl" (chỉ ảnh): ảnh rộng (panorama > 2:1). "lr"/"rl" = scale lấp đầy chiều cao khung, cửa sổ 16:9 chạy
      ngang trái→phải / phải→trái suốt (out - in) giây, ease in-out (smoothstep), toạ độ sub-pixel (dựng ở 4x/2x rồi thu nhỏ).
      "fit" (mặc định, kể cả ảnh rộng không ghi pan) = vừa chiều rộng trên nền mờ như ảnh dọc. Ảnh không rộng hơn khung
      thì "lr"/"rl" tự về "fit" kèm cảnh báo. pan và kenburns không dùng cùng lúc (pan thắng).
  "transpose": 1|2 (video): xoay hình 90° (1 = theo chiều kim đồng hồ, 2 = ngược) cho video dọc lưu ngang không có thẻ rotation; tự bật fill blur.
  "fill": "blur"|"pad" (video và covers): nguồn không vừa khung 16:9 thì phần thừa là nền chính khung hình phóng to làm mờ,
      tối nhẹ ("blur", như ảnh dọc) hay viền đen ("pad"). Mặc định: tự "blur" khi nguồn dọc (rộng/cao < 1, đã tính
      rotation), ngoài ra "pad" như cũ nên cache nguồn ngang không đổi. Bản dọc 9:16 và đoạn có stabilize luôn dùng pad.
  "music_duck_db": số dB <= 0 (video): trong đoạn này nhạc nền (audio có duck_under_dialog) bị ép xuống đúng mức đó
      (ramp 0.25 s ngoài hai đầu đoạn; -90 ≈ tắt hẳn). Dùng cho đoạn có nhạc/lời hát THẬT trong xe cần nghe, hoặc để nhạc nền
      không đè lên nhạc gốc. Đoạn kề nhau gộp lại. Không đổi tiếng gốc (muốn hạ tiếng gốc dùng audio_gain_db).

  "punch_x", "punch_y": 0–1, mặc định 0.5 (video và covers) chọn tâm vùng crop của punch_in:
      0 = sát trái/trên, 1 = sát phải/dưới; x = (iw - iw/punch_in) * punch_x, y = (ih - ih/punch_in) * punch_y.
      Chỉ có tác dụng khi punch_in > 1. Bản dọc: áp sau khi crop 9:16 theo crop_x. Chỉ vào khoá cache khi khác 0.5.

Trường nâng cao (EDL cũ không có các trường này vẫn render y như cũ, cache cũ vẫn dùng được):

  "stabilize": 0.0–1.0   (video và covers) chống rung. 0 = tắt. Smoothing ~ stabilize * 0.75 * fps nguồn
      (mỗi phía), tự zoom tối ưu (optzoom) để không lộ viền đen. Dùng vidstab hai lượt: vidstabdetect
      ghi Edit/.cache/stab/<hash src+in+out+độ phân giải>.trf, rồi vidstabtransform. Phải detect ở CÙNG độ phân giải
      với lúc transform (file .trf là vector chuyển động theo pixel, không scale được), nên proxy detect 1080p,
      final detect 4K (chậm hơn nhiều, chỉ chạy cho đoạn có stabilize). Không có libvidstab -> fallback `deshake`
      (một lượt) và in cảnh báo.

  "audio_lead": s   (video) audio của đoạn bắt đầu sớm s giây, đè lên cuối đoạn trước (J-cut).
  "audio_tail": s   (video) audio của đoạn kéo dài s giây sang đầu đoạn sau (L-cut).
      Không đổi thời lượng hình. Audio thêm lấy từ file nguồn (in - lead*speed, out + tail*speed), chồng bằng crossfade
      0.15 s, còn audio của đoạn kia trong khoảng chồng lấn bị ép xuống ~-18 dB. Lead/tail bị cắt bớt nếu vượt quá
      đầu timeline, cuối timeline hoặc hết file nguồn. Audio ducking của nhạc nhận cả phần lead/tail.

  "xfade": s, "xfade_type": "fade"|"fadeblack"|"wipeleft"|"slideleft"|"smoothleft"|"circleopen"
      (video) hoà hình + tiếng với đoạn TRƯỚC trong s giây đầu của đoạn này. KHÔNG đổi thời lượng:
      tổng thời lượng và `at` của mọi thứ tính như cắt thẳng (at_i = tổng seg_duration các đoạn trước).
      Cách làm: đoạn này được render kèm một "nền" dài s giây là phần video+tiếng NGAY SAU điểm `out` của đoạn trước
      (cùng src/speed/grade, cần đủ footage sau `out`), rồi blend bằng ffmpeg xfade trong s giây đầu của đoạn này.
      Nghĩa là đoạn trước chạy tiếp (không lặp lại) trong lúc mờ sang đoạn này, hình của đoạn này không mất frame nào.
      Nếu đoạn trước là ảnh, có `freeze`, hoặc hết footage sau `out` thì nền là frame cuối của đoạn trước giữ nguyên.
      Đoạn đầu timeline bỏ qua xfade. s bị cắt còn tối đa 90% thời lượng đoạn.

  Top-level "overlays": [ {id, src, at, duration, scale?, anchor?} ]  (ProRes alpha phủ lên covers, dưới phụ đề)
      "scale": 0.5–1.0 (tuỳ chọn): thu nhỏ overlay còn (W*s, H*s) lúc ghép, khỏi render lại file motion. Mặc định 1 = như cũ.
      "anchor": [ax, ay] (tuỳ chọn, 0–1, mặc định [0.5, 0.5]): điểm của khung hình đứng yên khi thu nhỏ (thường là tâm
      phần nội dung nhìn thấy của overlay) -> overlay đặt tại x = ax*W*(1-s), y = ay*H*(1-s), giữ nguyên góc/cạnh của nó.
      Chỉ dùng cho chữ chú thích; vòng khoanh/callout phải khớp hình thì đừng đặt scale.

  Top-level "covers": [ {id, src, in, out, at, speed?, grade?, punch_in?, stabilize?, audio_gain_db?, transition_in/out?} ]
      B-roll phủ hình lên track chính (audio track chính vẫn chạy). `at` tính trên timeline cuối. Thứ tự lớp:
      main < covers < overlays < subs. audio_gain_db mặc định -90 (tắt tiếng cover); > -60 thì tiếng cover được trộn vào.
      transition_in/out = "fade": hoà alpha 0.25 s với hình bên dưới.

Cách làm:
  1. Mỗi mục `video` (và mỗi cover) được render thành một đoạn trung gian cùng định dạng, cache theo hash
     (Edit/.cache/<profile>/). Sửa EDL thì chỉ render lại các đoạn đã đổi.
  2. Nối các đoạn bằng concat demuxer, không encode lại (chỉ HÌNH; tiếng ghép riêng thành dialog.wav đúng số mẫu). Mỗi đoạn kèm `duration` = seg_duration để mọi đoạn chiếm đúng
     thời lượng EDL (không có thì file thật dài hơn 0–30 ms mỗi đoạn, hình+thoại trôi khỏi overlay/nhạc/SFX neo theo EDL).
  3. Mix audio (thoại + lead/tail + nhạc có ducking + SFX + tiếng cover) -> loudnorm 2 lượt về -14 LUFS.
  4. Pass cuối: covers, overlay (`overlays`, ProRes alpha), phụ đề, ghép audio.
"""
import argparse
import bisect
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]

PROFILES = {
    "proxy": {"w": 1920, "h": 1080, "fps": "30000/1001", "pix": "yuv420p",
              "venc": ["-c:v", "libx264", "-crf", "20", "-preset", "veryfast"]},
    "final": {"w": 3840, "h": 2160, "fps": None, "pix": "yuv420p10le", "venc": None},  # venc lấy từ config.json
    "vertical": {"w": 1080, "h": 1920, "fps": "30000/1001", "pix": "yuv420p",
                 "venc": ["-c:v", "libx264", "-crf", "19", "-preset", "medium"]},
}

XFADE_TYPES = {"fade", "fadeblack", "wipeleft", "slideleft", "smoothleft", "circleopen"}
JL_FADE = 0.15       # giây crossfade khi audio lead/tail chồng lên đoạn kia
JL_DUCK = 0.12       # hệ số âm lượng của đoạn kia trong khoảng chồng lấn (~-18 dB)
COVER_FADE = 0.25    # giây hoà alpha của cover
COVER_AUDIO_OFF = -60  # audio_gain_db <= mức này thì coi như cover câm


def graph_to_file(cmd):
    """Windows giới hạn dòng lệnh ~32k ký tự: filter_complex dài (nhiều audio/overlay) ghi ra file, nạp bằng `-/filter_complex`."""
    cmd = [str(c) for c in cmd]
    if "-filter_complex" in cmd and len(subprocess.list2cmdline(cmd)) > 30000:
        i = cmd.index("-filter_complex")
        fd, fpath = tempfile.mkstemp(suffix=".ffgraph")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(cmd[i + 1])
        cmd[i:i + 2] = ["-/filter_complex", fpath]
    return cmd


def run(cmd, cwd=None):
    cmd = graph_to_file(cmd)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    if r.returncode != 0:
        sys.exit(f"ffmpeg lỗi:\n{' '.join(map(str, cmd))}\n{r.stderr[-2000:]}")
    return r.stdout


def probe(path):
    return json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]))


@lru_cache(maxsize=None)
def source_info(path):
    """(thời lượng, có audio, fps) của file nguồn, cache theo đường dẫn."""
    info = probe(path)
    vs = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    num, _, den = (vs.get("avg_frame_rate") or "30/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 30.0
    return (float(info["format"].get("duration", 0)), any(s["codec_type"] == "audio" for s in info["streams"]),
            fps or 30.0)


@lru_cache(maxsize=None)
def source_aspect(path):
    """Tỉ lệ rộng/cao của khung hình sau khi xoay (iPhone dọc hay lưu 1920x1080 + rotation 90)."""
    vs = next((s for s in probe(path)["streams"] if s["codec_type"] == "video"), {})
    w, h = int(vs.get("width", 16)), int(vs.get("height", 9))
    rot = 0
    for sd in vs.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(float(sd["rotation"]))
    rot = rot or int(float((vs.get("tags") or {}).get("rotate", 0)))
    if abs(rot) % 180 == 90:
        w, h = h, w
    return w / h


def blur_fill_filter(W, H, tag="bf"):
    """Nền = chính khung hình phóng to lấp đầy rồi làm mờ + tối nhẹ, hình gốc vừa khung đặt giữa. Một phần tử filter
    (có nhãn), dùng được trong chuỗi -vf hay filter_complex. Làm mờ ở 1/4 độ phân giải cho nhanh."""
    bw, bh = max(W // 4, 2) // 2 * 2, max(H // 4, 2) // 2 * 2
    return (f"split=2[{tag}a][{tag}b];"
            f"[{tag}a]scale={bw}:{bh}:force_original_aspect_ratio=increase,crop={bw}:{bh},boxblur=10:2,"
            f"eq=brightness=-0.08,scale={W}:{H}:flags=bicubic,setsar=1[{tag}bg];"
            f"[{tag}b]scale={W}:{H}:force_original_aspect_ratio=decrease[{tag}fg];"
            f"[{tag}bg][{tag}fg]overlay=(W-w)/2:(H-h)/2")


def final_encoder():
    cfg = json.loads((KIT / "config.json").read_text(encoding="utf-8")) if (KIT / "config.json").exists() else {}
    args = (cfg.get("encoderArgs") or "-c:v libx265 -crf 18 -preset medium").split()
    if "hevc_qsv" in args:
        args += ["-profile:v", "main10"]
    return args


def seg_duration(seg):
    """Thời lượng trên timeline của một mục video (kể cả freeze ở cuối)."""
    return (float(seg["out"]) - float(seg["in"])) / float(seg.get("speed", 1.0)) + float(seg.get("freeze", 0))


IMAGE_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif"}


@lru_cache(maxsize=None)
def has_vidstab():
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stdout
    ok = "vidstabdetect" in out and "vidstabtransform" in out
    if not ok:
        print("CẢNH BÁO: ffmpeg không có libvidstab, chống rung dùng deshake (kém hơn).", file=sys.stderr)
    return ok


def stab_method():
    return "vidstab" if has_vidstab() else "deshake"


def stab_res(prof):
    """Độ phân giải làm việc của chống rung. Bản dọc ổn định ở 1920x1080 rồi mới crop 9:16."""
    p = PROFILES[prof]
    return (1920, 1080) if prof == "vertical" else (p["w"], p["h"])


def stab_filters(proj, seg, src, prof, cache):
    """Các filter chống rung chèn sau bước scale/pad. Trả về (danh sách filter, thư mục cwd cần dùng)."""
    amount = max(0.0, min(float(seg["stabilize"]), 1.0))
    W, H = stab_res(prof)
    if not has_vidstab():
        r = int(round(8 + 56 * amount))  # rx/ry tối đa 64
        return [f"deshake=rx={r}:ry={r}:edge=mirror"], None
    sdir = cache.parent / "stab"
    sdir.mkdir(parents=True, exist_ok=True)
    key = json.dumps([str(src), src.stat().st_mtime, float(seg["in"]), float(seg["out"]), W, H, "d1"], default=str)
    trf = sdir / (hashlib.sha1(key.encode()).hexdigest()[:16] + ".trf")
    pre = f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black"
    if not trf.exists():
        print(f"  stabilize: phân tích chuyển động {seg.get('id', '')} ({W}x{H})...", flush=True)
        dur = float(seg["out"]) - float(seg["in"])
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{float(seg['in']):.3f}", "-t", f"{dur:.3f}", "-i", str(src),
             "-vf", f"{pre},vidstabdetect=shakiness=6:accuracy=9:result={trf.name}", "-an", "-f", "null", "-"], cwd=sdir)
    fps = source_info(src)[2]
    smooth = max(1, int(round(amount * 0.75 * fps)))
    return [f"vidstabtransform=input={trf.name}:smoothing={smooth}:optzoom=1:zoomspeed=0.25:crop=black:interpol=bicubic"], sdir


def still_source(src, cache):
    """Ảnh HEIC là lưới tile, ffmpeg chỉ giải mã được qua filtergraph riêng -> chuyển sang PNG một lần (cache)."""
    if src.suffix.lower() not in (".heic", ".heif"):
        return src
    png = cache.parent / "stills" / (hashlib.sha1(f"{src}{src.stat().st_mtime}".encode()).hexdigest()[:16] + ".png")
    if not png.exists():
        png.parent.mkdir(parents=True, exist_ok=True)
        run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-frames:v", "1", str(png)])
    return png


def xfade_fc(vown, aown, ext, s, typ, dur, fps, pix):
    """Filter blend s giây đầu của đoạn (nhãn vown/aown) với clip nền (input số `ext`). Ra nhãn [v] và [a].
    Thời lượng ra = dur (xfade offset 0: s của nền + dur của đoạn - s chồng)."""
    return [f"[{ext}:v]trim=duration={s:.3f},setpts=PTS-STARTPTS,fps={fps},setsar=1,format={pix},settb=AVTB[xe]",
            f"{vown}settb=AVTB[xo]",
            f"[xe][xo]xfade=transition={typ}:duration={s:.3f}:offset=0[v]",
            f"[{ext}:a]atrim=duration={s:.3f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
            f"afade=t=out:st=0:d={s:.3f}:curve=qsin,apad=whole_dur={dur:.3f}[xa]",
            f"{aown}[xa]amix=inputs=2:normalize=0:duration=longest[a]"]


@lru_cache(maxsize=None)
def image_size(path):
    vs = next(s for s in probe(path)["streams"] if s["codec_type"] == "video")
    return int(vs["width"]), int(vs["height"])


def render_still(proj, seg, prof, cache, grade_default="", xf=None):
    """Ảnh tĩnh -> đoạn video dài (out - in) giây. Mặc định ảnh đứng yên, đặt giữa trên nền chính nó phóng to làm mờ.
    `kenburns` (mức zoom cuối, mặc định 1.0 = đứng yên; 1.03-1.06 = zoom chậm) và `pan` ("lr"|"rl"|"fit", cho ảnh rộng).
    Chống giật: dựng khung ở độ phân giải gấp SS lần (proxy 4x, final 2x), cắt/zoom ở độ phân giải đó rồi mới thu
    nhỏ về khung chuẩn, nên toạ độ làm tròn nguyên pixel chỉ còn lệch 1/SS pixel đầu ra."""
    src = proj / seg["src"]
    dur = seg_duration(seg)
    kb = float(seg.get("kenburns", 1.0))
    pan = seg.get("pan")  # None | "fit" | "lr" | "rl"
    grade = seg.get("grade", grade_default)
    fade = seg.get("transition_in") == "fade", seg.get("transition_out") == "fade"
    p = PROFILES[prof]
    W, H, fps = p["w"], p["h"], p["fps"] or "60000/1001"
    img = still_source(src, cache)
    iw, ih = image_size(img)
    if pan in ("lr", "rl") and iw / ih <= W / H * 1.02:
        print(f"CẢNH BÁO: pan '{pan}' ở {seg.get('id', '')} cần ảnh rộng hơn khung (ảnh {iw}x{ih}), dùng 'fit'.",
              file=sys.stderr)
        pan = "fit"
    if pan not in (None, "fit", "lr", "rl"):
        print(f"CẢNH BÁO: pan '{pan}' không hợp lệ ở {seg.get('id', '')}, dùng 'fit'.", file=sys.stderr)
        pan = "fit"
    moving = pan in ("lr", "rl")
    zoom = kb > 1.0 and not moving
    ss = (4 if prof != "final" else 2) if (moving or zoom) else 1
    key_l = ["still3", str(src), dur, kb, pan or "", grade, fade, prof, ss, src.stat().st_mtime]
    if xf:
        key_l.append({"xf": [xf[0].name, xf[1], xf[2]]})
    key = json.dumps(key_l, sort_keys=True)
    out = cache / (hashlib.sha1(key.encode()).hexdigest()[:16] + ".mp4")
    if out.exists():
        return out
    frames = max(int(round(dur * eval(fps))), 1)
    num, _, den = fps.partition("/")
    last = "[sv]" if xf else "[v]"
    tail = ((f",{grade}" if grade else "") + f",format={p['pix']}" + (",fade=t=in:st=0:d=0.4" if fade[0] and not xf else "") +
            (f",fade=t=out:st={max(dur - 0.4, 0):.3f}:d=0.4" if fade[1] else "") + last)
    if moving:
        # Ảnh scale lấp đầy chiều cao, cửa sổ crop W:H chạy ngang với ease in-out (smoothstep), toạ độ ở độ phân giải ss
        pr = f"n/{max(frames - 1, 1)}"
        e = f"({pr})*({pr})*(3-2*({pr}))"
        xe = e if pan == "lr" else f"(1-{e})"
        fc = [f"[0:v]scale=-2:{H * ss}:flags=lanczos,setsar=1,loop=loop={frames}:size=1:start=0,"
              f"setpts=N*{den or 1}/{num}/TB,crop={W * ss}:{H * ss}:'(iw-ow)*{xe}':0,"
              f"scale={W}:{H}:flags=lanczos,setsar=1,fps={fps}" + tail]
    else:
        # bg: ảnh phóng to làm mờ (làm ở khung chuẩn rồi nâng lên ss); fg: ảnh vừa khung ở độ phân giải ss
        fc = [f"[0:v]split=2[a][b]",
              f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=40:2,eq=brightness=-0.08"
              + (f",scale={W * ss}:{H * ss}" if ss > 1 else "") + "[bg]",
              f"[b]scale={W * ss}:{H * ss}:force_original_aspect_ratio=decrease[fg]",
              "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,"
              f"zoompan=z='1+{kb - 1 if zoom else 0:.4f}*on/{frames}':"
              f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={fps}" + tail]
    cmd = ["ffmpeg", "-v", "error", "-y", "-framerate", fps, "-i", str(img),
           "-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    if xf:
        cmd += ["-i", str(xf[0])]
        fc += xfade_fc("[sv]", "[1:a]", 2, xf[1], xf[2], dur, fps, p["pix"])
        maps = ["-map", "[v]", "-map", "[a]"]
    else:
        maps = ["-map", "[v]", "-map", "1:a:0"]
    cmd += ["-filter_complex", ";".join(fc)] + maps + ["-frames:v", str(frames), "-t", f"{dur:.3f}"]
    cmd += (p["venc"] or final_encoder()) + ["-c:a", "aac", "-b:a", "256k", "-ar", "48000", str(out)]
    run(cmd)
    return out


def render_segment(proj, seg, prof, cache, grade_default="", xf=None, open_in=False, open_out=False):
    """Một mục video -> đoạn trung gian chuẩn hoá. Trả về đường dẫn.
    xf = (clip nền, s, kiểu) nếu có xfade; open_in/open_out = bỏ afade 0.05 s đầu/cuối (audio liền mạch với clip kề)."""
    src = proj / seg["src"]
    if src.suffix.lower() in IMAGE_EXT:
        return render_still(proj, seg, prof, cache, grade_default, xf)
    speed = float(seg.get("speed", 1.0))
    punch = float(seg.get("punch_in", 1.0))
    gain = float(seg.get("audio_gain_db", 0))
    fade = seg.get("transition_in") == "fade", seg.get("transition_out") == "fade"
    punch_x = float(seg.get("punch_x", 0.5))  # tâm vùng crop của punch_in (0 = trái/trên, 1 = phải/dưới)
    punch_y = float(seg.get("punch_y", 0.5))
    crop_x = float(seg.get("crop_x", 0.5))  # vị trí khung crop ngang khi làm bản dọc (0 = trái, 1 = phải)
    freeze = float(seg.get("freeze", 0))    # giây dừng hình ở cuối đoạn (để chèn chữ/meme)
    grade = seg.get("grade", grade_default)  # chuỗi filter ffmpeg chỉnh màu, "" = không chỉnh
    stab = max(0.0, min(float(seg.get("stabilize", 0)), 1.0))
    # fill: "blur" = nền mờ thay vì pad đen; mặc định tự bật cho nguồn dọc (tỉ lệ < 1). Bản dọc 9:16 và stabilize không dùng.
    tp = int(seg.get("transpose", 0) or 0)  # 1 = xoay 90° theo chiều kim đồng hồ, 2 = ngược chiều (video dọc lưu ngang, không có thẻ rotation)
    fill = seg.get("fill") or ("blur" if (source_aspect(src) < 1.0 or tp in (1, 2)) else "")
    if fill not in ("", "blur", "pad"):
        print(f"CẢNH BÁO: fill '{fill}' không hợp lệ ở {seg.get('id', '')}, bỏ qua.", file=sys.stderr)
        fill = ""
    if prof == "vertical" or stab > 0 or fill == "pad":
        fill = ""
    key_l = [str(src), seg["in"], seg["out"], speed, punch, gain, fade, crop_x, freeze, grade, prof,
             src.stat().st_mtime]
    extra = {}  # trường mới chỉ vào khóa khi dùng -> cache của EDL cũ giữ nguyên
    if punch_x != 0.5 or punch_y != 0.5:
        extra["punch_xy"] = [punch_x, punch_y]
    if fill == "blur":  # chỉ vào khoá khi dùng -> cache nguồn ngang giữ nguyên
        extra["fill"] = "blur"
    if tp:
        extra["transpose"] = tp
    if stab > 0:
        extra["stab"] = [stab, stab_method()]
    if xf:
        extra["xf"] = [xf[0].name, xf[1], xf[2]]
    if open_in:
        extra["open_in"] = 1
    if open_out:
        extra["open_out"] = 1
    if extra:
        key_l.append(extra)
    key = json.dumps(key_l, sort_keys=True, default=str)
    out = cache / (hashlib.sha1(key.encode()).hexdigest()[:16] + ".mp4")
    if out.exists():
        return out

    p = PROFILES[prof]
    dur_in = float(seg["out"]) - float(seg["in"])
    dur_out = dur_in / speed + freeze
    has_audio = source_info(src)[1]
    fps = p["fps"] or "60000/1001"

    W, H = p["w"], p["h"]
    cwd = None
    pad = [f"scale={W}:{H}:force_original_aspect_ratio=decrease", f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black"]
    if stab > 0:
        sw, sh = stab_res(prof)
        vf = [f"scale={sw}:{sh}:force_original_aspect_ratio=decrease", f"pad={sw}:{sh}:(ow-iw)/2:(oh-ih)/2:black"]
        sf, cwd = stab_filters(proj, seg, src, prof, cache)
        vf += sf
        vf += [f"crop=ih*9/16:ih:(iw-ih*9/16)*{crop_x}:0"] if prof == "vertical" else []
    elif prof == "vertical":
        # Crop 9:16 từ khung ngang theo crop_x, rồi scale
        vf = [f"crop=ih*9/16:ih:(iw-ih*9/16)*{crop_x}:0"]
    elif fill == "blur":
        vf = [blur_fill_filter(W, H)]
    else:
        vf = pad
    if tp in (1, 2):
        vf.insert(0, f"transpose={tp}")
    if punch > 1.0:
        vf.append(f"crop=iw/{punch}:ih/{punch}:(iw-iw/{punch})*{punch_x}:(ih-ih/{punch})*{punch_y}")
    vf += [f"scale={W}:{H}:flags=lanczos", "setsar=1"]
    if grade:
        vf.append(grade)
    vf += [f"setpts=(PTS-STARTPTS)/{speed}", f"fps={fps}", f"format={p['pix']}"]
    if freeze:
        vf.append(f"tpad=stop_mode=clone:stop_duration={freeze}")
    if fade[0] and not xf:
        vf.append("fade=t=in:st=0:d=0.4")
    if fade[1]:
        vf.append(f"fade=t=out:st={max(dur_out - 0.4, 0):.3f}:d=0.4")

    af = ["aresample=48000", "aformat=channel_layouts=stereo"]
    if speed != 1.0:
        af.append(f"atempo={max(speed, 0.5)}" if speed >= 0.5 else "volume=0")
    if freeze:
        af.append(f"apad=pad_dur={freeze}")
    af.append(f"volume={gain}dB")
    if xf:
        af.append(f"afade=t=in:st=0:d={xf[1]:.3f}:curve=qsin")
    elif not open_in:
        af.append("afade=t=in:st=0:d=0.05")
    if not open_out:
        af.append(f"afade=t=out:st={max(dur_out - 0.05, 0):.3f}:d=0.05")

    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{float(seg['in']):.3f}", "-t", f"{dur_in:.3f}", "-i", str(src)]
    if not has_audio:
        cmd += ["-f", "lavfi", "-t", f"{dur_out:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    ain = "0:a" if has_audio else "1:a"
    if xf:
        ext = 1 if has_audio else 2
        cmd += ["-i", str(xf[0])]
        fc = [f"[0:v]{','.join(vf)}[ov]", f"[{ain}]{','.join(af)}[oa]"]
        fc += xfade_fc("[ov]", "[oa]", ext, xf[1], xf[2], dur_out, fps, p["pix"])
        cmd += ["-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]", "-t", f"{dur_out:.3f}"]
    else:
        cmd += ["-vf", ",".join(vf), "-af", ",".join(af), "-map", "0:v:0", "-map", f"{ain}:0",
                "-t", f"{dur_out:.3f}"]
    cmd += (p["venc"] or final_encoder()) + ["-c:a", "aac", "-b:a", "256k", "-ar", "48000", str(out)]
    run(cmd, cwd=cwd)
    return out


# ---------- xfade ----------

def plan_xfade(proj, prev, seg):
    """Quyết định xfade của `seg` với đoạn `prev`. None nếu không có; ngược lại dict {s, type, kind}.
    kind 'cont' = nền là footage chạy tiếp sau `out` của prev; 'hold' = giữ frame cuối của prev."""
    s = float(seg.get("xfade", 0))
    if s <= 0 or prev is None:
        return None
    typ = seg.get("xfade_type", "fade")
    if typ not in XFADE_TYPES:
        print(f"CẢNH BÁO: xfade_type '{typ}' không hợp lệ ở {seg.get('id', '')}, dùng 'fade'.", file=sys.stderr)
        typ = "fade"
    s = max(0.05, min(s, seg_duration(seg) * 0.9))
    psrc = proj / prev["src"]
    kind = "hold"
    if psrc.suffix.lower() not in IMAGE_EXT and not float(prev.get("freeze", 0)):
        need = float(prev["out"]) + s * float(prev.get("speed", 1.0)) + 0.05
        if source_info(psrc)[0] >= need:
            kind = "cont"
    return {"s": s, "type": typ, "kind": kind}


def make_xfade_bg(proj, prev, prev_path, plan, prof, cache, grade_default):
    """Clip nền dài s giây cho xfade: footage chạy tiếp sau `out` của prev, hoặc frame cuối giữ nguyên."""
    s = plan["s"]
    if plan["kind"] == "cont":
        sp = float(prev.get("speed", 1.0))
        e = {k: v for k, v in prev.items() if k not in ("xfade", "xfade_type", "audio_lead", "audio_tail", "id", "note")}
        e.update({"in": float(prev["out"]), "out": float(prev["out"]) + s * sp, "freeze": 0,
                  "transition_in": None, "transition_out": None})
        return render_segment(proj, e, prof, cache, grade_default, open_in=True)
    key = json.dumps(["hold", prev_path.name, s, prof])
    out = cache / (hashlib.sha1(key.encode()).hexdigest()[:16] + ".mp4")
    if out.exists():
        return out
    p = PROFILES[prof]
    fps = p["fps"] or "60000/1001"
    fc = (f"[0:v]reverse,trim=end_frame=1,setpts=PTS-STARTPTS,fps={fps},tpad=stop_mode=clone:stop_duration={s + 0.5:.3f},"
          f"trim=duration={s:.3f},setpts=PTS-STARTPTS,format={p['pix']}[v]")
    cmd = ["ffmpeg", "-v", "error", "-y", "-sseof", "-0.2", "-i", str(prev_path),
           "-f", "lavfi", "-t", f"{s:.3f}", "-i", "anullsrc=r=48000:cl=stereo",
           "-filter_complex", fc, "-map", "[v]", "-map", "1:a:0", "-t", f"{s:.3f}"]
    cmd += (p["venc"] or final_encoder()) + ["-c:a", "aac", "-b:a", "256k", "-ar", "48000", str(out)]
    run(cmd)
    return out


# ---------- covers ----------

def cover_gain(cv):
    return float(cv.get("audio_gain_db", -90))


def render_cover(proj, cv, prof, cache, grade_default):
    """Cover -> clip trung gian chuẩn hoá (như đoạn video). Fade alpha do pass cuối làm nên bỏ transition ở đây."""
    e = {k: v for k, v in cv.items() if k not in ("at", "transition_in", "transition_out", "xfade", "audio_lead", "audio_tail")}
    e["audio_gain_db"] = cover_gain(cv)
    return render_segment(proj, e, prof, cache, grade_default)


def frame_count(path):
    """Số frame hình thật của một đoạn trung gian (đếm gói, không giải mã)."""
    o = run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
             "stream=nb_read_packets", "-of", "csv=p=0", str(path)])
    return int(o.split()[0].strip(","))


def build_dialog(segs, durs, out):
    """Ghép audio các đoạn thành dialog.wav (s16 stereo 48 kHz) dài chính xác theo timeline.
    Mỗi đoạn được giải mã riêng rồi cắt/đệm câm đúng số mẫu = round(end*48000) - round(start*48000) (làm tròn theo mốc
    cộng dồn nên không tích lỗi), nhờ đó tiếng khớp hình ở mọi đoạn, không phụ thuộc priming/padding của AAC.
    `durs` = thời lượng HÌNH thật của từng đoạn (số frame / fps)."""
    import wave
    t, pos = 0.0, 0
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(48000)
        for path, d in zip(segs, durs):
            t += d
            n = round(t * 48000) - pos
            pos += n
            r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-map", "0:a:0", "-ac", "2", "-ar", "48000",
                                "-f", "s16le", "-"], capture_output=True)
            raw = r.stdout[:n * 4]
            w.writeframes(raw + bytes(n * 4 - len(raw)))
    return out


# ---------- J/L-cut ----------

def jl_plan(proj, segs_edl, starts, total):
    """Tính các miếng audio lead/tail và cửa sổ ép tiếng đoạn kia.
    Trả về (patches, ducks): patch = dict(src, ss, dur, at, speed, gain, fi, fo); duck = (a, b, ramp_down, ramp_up)."""
    patches, ducks = [], []
    for i, seg in enumerate(segs_edl):
        lead, tail = float(seg.get("audio_lead", 0)), float(seg.get("audio_tail", 0))
        src = proj / seg["src"]
        if (lead <= 0 and tail <= 0) or src.suffix.lower() in IMAGE_EXT or not source_info(src)[1]:
            continue
        speed, gain = float(seg.get("speed", 1.0)), float(seg.get("audio_gain_db", 0))
        t0, t1 = starts[i], starts[i] + seg_duration(seg)
        if lead > 0 and i > 0:
            L = min(lead, t0, float(seg["in"]) / speed)
            if L >= 0.05:
                patches.append({"src": src, "ss": float(seg["in"]) - L * speed, "dur": (L + 0.05) * speed, "at": t0 - L,
                                "speed": speed, "gain": gain, "fi": min(JL_FADE, L), "fo": 0.05})
                ducks.append((t0 - L, t0, True, False))
        if tail > 0 and i < len(segs_edl) - 1:
            T = min(tail, total - t1, (source_info(src)[0] - float(seg["out"])) / speed)
            if T >= 0.05:
                patches.append({"src": src, "ss": float(seg["out"]) - 0.05 * speed, "dur": (T + 0.05) * speed, "at": t1 - 0.05,
                                "speed": speed, "gain": gain, "fi": 0.05, "fo": min(JL_FADE, T)})
                ducks.append((t1, t1 + T, False, True))
    return patches, ducks


def duck_expr(ducks):
    """Biểu thức aeval: hệ số âm lượng theo t, ép về JL_DUCK trong từng cửa sổ (ramp JL_FADE ở đầu/cuối nếu có)."""
    terms = []
    for a, b, rd, ru in ducks:
        r = JL_FADE
        down = f"clip((t-{a:.4f})/{r},0,1)" if rd else f"gte(t,{a:.4f})"
        up = f"clip(({b:.4f}-t)/{r},0,1)" if ru else f"lt(t,{b:.4f})"
        terms.append(f"if(between(t,{a:.4f},{b:.4f}),1-{1 - JL_DUCK}*min({down},{up}),1)")
    return "*".join(terms)


MUSIC_DUCK_RAMP = 0.25  # giây hạ/nâng nhạc nền quanh đoạn có music_duck_db


def music_duck_expr(vids, starts):
    """Biểu thức volume (eval=frame) cho bus nhạc nền theo `music_duck_db` (dB, <= 0) của từng đoạn video.
    Trong đoạn: nhạc nền về đúng mức đó; ramp 0.25 s nằm NGOÀI hai đầu đoạn. Đoạn kề nhau cùng mức thì gộp, khác mức
    thì lấy mức thấp hơn. Trả về "" nếu EDL không dùng trường này."""
    wins = []
    for seg, a in zip(vids, starts):
        db = seg.get("music_duck_db")
        if db is None:
            continue
        g = 10 ** (min(float(db), 0.0) / 20)
        b = a + seg_duration(seg)
        if wins and abs(wins[-1][2] - g) < 1e-9 and a - wins[-1][1] <= 2 * MUSIC_DUCK_RAMP:
            wins[-1][1] = b
        else:
            wins.append([a, b, g])
    r, terms = MUSIC_DUCK_RAMP, []
    for a, b, g in wins:
        terms.append(f"if(between(t,{a - r:.4f},{b + r:.4f}),1-{1 - g:.6f}*min(1,min(({r}+t-{a:.4f})/{r},({r}+{b:.4f}-t)/{r})),1)")
    expr = ""
    for t in reversed(terms):
        expr = t if not expr else f"min({t},{expr})"
    return expr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--edl", default=None)
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--vertical", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--project", default=".")
    ap.add_argument("--audio-only", action="store_true",
                    help="chỉ làm lại tiếng (nhạc/SFX/thoại) và ghép vào hình của file xuất đã có; dùng khi hình không đổi")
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
    vids = edl["video"]

    # 1. Từng đoạn
    plans = [plan_xfade(proj, vids[i - 1] if i else None, seg) for i, seg in enumerate(vids)]
    segs, starts, t = [], [], 0.0
    for i, seg in enumerate(vids):
        xf = None
        if plans[i]:
            xf = (make_xfade_bg(proj, vids[i - 1], segs[i - 1], plans[i], prof, cache, grade_default),
                  plans[i]["s"], plans[i]["type"])
        # đoạn trước xfade kiểu 'cont' thì audio phải liền mạch với nền -> bỏ afade 0.05 s cuối
        nxt = plans[i + 1] if i + 1 < len(vids) else None
        path = render_segment(proj, seg, prof, cache, grade_default, xf=xf, open_out=bool(nxt and nxt["kind"] == "cont"))
        segs.append(path)
        starts.append(t)
        print(f"[{i + 1}/{len(vids)}] {t:7.2f}s  {seg.get('id', '')}  {seg.get('note', '')[:60]}", flush=True)
        t += seg_duration(seg)
    total = t
    covers = []
    for cv in sorted(edl.get("covers", []), key=lambda c: float(c["at"])):
        if prof == "vertical" and cv.get("vertical") is False:
            continue
        covers.append((cv, render_cover(proj, cv, prof, cache, grade_default)))
        print(f"  cover {cv.get('id', '')} at {float(cv['at']):.2f}s", flush=True)

    # 1b. Timeline thật theo số frame: mỗi đoạn làm tròn frame riêng nên lệch lưới ±1 frame, cộng dồn tới ~10 frame
    # (hình trễ ~0.3 s so với tiếng/overlay cuối video). Lấy thời lượng thật từng đoạn, dời mọi mốc `at` (audio, cover,
    # overlay) theo đoạn chứa nó -> tiếng, nhạc, SFX, overlay bám đúng hình.
    fps_tl = float(Fraction(PROFILES[prof]["fps"] or "60000/1001"))
    durs = [frame_count(p) / fps_tl for p in segs]
    edl_starts, starts = starts, [sum(durs[:i]) for i in range(len(durs))]
    total = sum(durs)

    def remap(x):
        x = float(x)
        i = max(0, bisect.bisect_right(edl_starts, x) - 1)
        return round(starts[i] + (x - edl_starts[i]), 4)

    # Lưu timeline thật để qa_cut.py đối chiếu đúng (không so với thời gian EDL thô)
    (cache / "timeline.json").write_text(json.dumps({
        "fps": fps_tl, "total": total,
        "segments": [{"id": seg.get("id", ""), "edl_start": e, "start": a, "dur": d}
                     for seg, e, a, d in zip(vids, edl_starts, starts, durs)]}, ensure_ascii=False, indent=1), encoding="utf-8")
    shift = max(abs(a - b) for a, b in zip(starts, edl_starts))
    print(f"  timeline theo frame thật: lệch tối đa so với EDL {shift * 1000:.0f} ms (đã dời mốc audio/cover/overlay)", flush=True)
    for item in edl.get("audio", []) + edl.get("overlays", []):
        item["at"] = remap(item["at"])
    for cv, _ in covers:
        cv["at"] = remap(cv["at"])

    # 2. Nối
    lst = cache / "concat.txt"
    # `duration` = thời lượng thật của từng file (đúng số frame), concat không chồng/thiếu frame.
    lst.write_text("".join(f"file '{p.as_posix()}'\nduration {d:.6f}\n" for p, d in zip(segs, durs)),
                   encoding="utf-8")
    joined = cache / "joined.mp4"
    # Chỉ copy HÌNH. Audio AAC nối bằng concat copy bị lệch: mỗi file mang thêm priming/padding (~30 ms) nên khi giải mã
    # liền mạch, tiếng dài hơn hình ~30 ms mỗi đoạn và trôi dần (156 đoạn -> lệch ~4.6 s). Tiếng làm riêng ở dialog.wav.
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-map", "0:v:0", "-c", "copy",
         "-an", str(joined)])
    dialog = build_dialog(segs, durs, cache / "dialog.wav")

    # 3. Overlay + mix audio + loudnorm
    default_out = {"proxy": proj / "Edit" / "rough_cut.mp4",
                   "final": proj / "Export" / f"{meta['slug']}_4K.mp4",
                   "vertical": proj / "Export" / f"{meta['slug']}_shorts.mp4"}[prof]
    out = Path(args.out) if args.out else default_out
    out.parent.mkdir(parents=True, exist_ok=True)
    W, H = PROFILES[prof]["w"], PROFILES[prof]["h"]

    # 3a. Mix audio (thoại gốc + lead/tail + nhạc có ducking + SFX + tiếng cover) -> mix.wav
    ain, fc, n = ["-i", str(dialog)], [], 1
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
            fo = min(float(a["fade_out"]), float(a["duration"]))  # đoạn ngắn hơn fade: afade không nhận st âm
            chain += f",afade=t=out:st={float(a['duration']) - fo:.3f}:d={fo:.3f}"
        chain += f",volume={float(a.get('gain_db', 0))}dB,adelay={at_ms}|{at_ms}[a{n}]"
        fc.append(chain)
        (music if a.get("duck_under_dialog") else sfx).append(f"[a{n}]")
        n += 1

    # tiếng cover (đã áp audio_gain_db khi render cover) -> như SFX
    for cv, cpath in covers:
        if cover_gain(cv) <= COVER_AUDIO_OFF:
            continue
        ain += ["-i", str(cpath)]
        at_ms = int(float(cv["at"]) * 1000)
        fc.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={at_ms}|{at_ms}[a{n}]")
        sfx.append(f"[a{n}]")
        n += 1

    # J/L-cut: thoại gốc bị ép trong khoảng chồng lấn + chồng các miếng audio lấy từ file nguồn
    dsrc = "[0:a]"
    patches, ducks = jl_plan(proj, vids, starts, total)
    if patches:
        fc.append(f"[0:a]aeval=exprs='val(ch)*({duck_expr(ducks)})':c=same[bed]")
        names = ["[bed]"]
        for pt in patches:
            ain += ["-ss", f"{pt['ss']:.4f}", "-t", f"{pt['dur']:.4f}", "-i", str(pt["src"])]
            sp, at_ms = pt["speed"], int(round(pt["at"] * 1000))
            chain = f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo"
            if sp != 1.0:
                chain += f",atempo={max(sp, 0.5)}"
            d = pt["dur"] / sp
            chain += (f",asetpts=PTS-STARTPTS,volume={pt['gain']}dB,afade=t=in:st=0:d={pt['fi']:.3f}"
                      f",afade=t=out:st={max(d - pt['fo'], 0):.3f}:d={pt['fo']:.3f},adelay={at_ms}|{at_ms}[p{n}]")
            fc.append(chain)
            names.append(f"[p{n}]")
            n += 1
        fc.append(f"{''.join(names)}amix=inputs={len(names)}:normalize=0:duration=first[dlg0]")
        dsrc = "[dlg0]"

    if music or sfx:
        fc.append(f"{dsrc}asplit=2[dlg][sc]")
        if music:
            mduck = music_duck_expr(vids, starts)
            fc.append(f"{''.join(music)}amix=inputs={len(music)}:normalize=0[mus{'0' if mduck else ''}]")
            if mduck:  # music_duck_db: ép nhạc nền xuống ở những đoạn có tiếng/nhạc gốc cần nghe rõ
                fc.append(f"[mus0]volume='{mduck}':eval=frame[mus]")
            fc.append("[mus][sc]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=600[duck]")
        else:
            fc.append("[sc]anullsink")
        parts = ["[dlg]"] + (["[duck]"] if music else []) + sfx
        fc.append(f"{''.join(parts)}amix=inputs={len(parts)}:normalize=0:duration=first[mix]")
    else:
        fc.append(f"{dsrc}anull[mix]")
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

    if args.audio_only:  # hình giữ nguyên (copy), chỉ thay tiếng — tiết kiệm cả pass cuối
        if not out.exists():
            sys.exit(f"--audio-only cần file xuất đã có: {out}")
        tmp = out.with_name(out.stem + ".audio_tmp" + out.suffix)
        run(["ffmpeg", "-v", "error", "-y", "-i", str(out), "-i", str(mix), "-map", "0:v", "-c:v", "copy", "-map", "1:a",
             "-af", loud, "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-t", f"{total:.3f}", "-movflags", "+faststart",
             str(tmp)])
        os.replace(tmp, out)
        print(f"Xong (chỉ tiếng): {out}  (loudness gốc {m['input_i']} LUFS → -14)")
        return

    # 3c. Hình: covers + overlay + phụ đề, ghép với audio đã chuẩn hoá (lớp: main < covers < overlays < subs)
    # Pass cuối chia theo khúc thời gian: mỗi `movie=` giữ bộ giải mã ProRes 4444 riêng, 150+ lớp trong một lệnh làm
    # ffmpeg hết RAM và chết không báo lỗi. Mỗi khúc chỉ nạp lớp của khúc đó; cắt ở chỗ không có lớp nào đang hiện,
    # đúng lưới frame, rồi nối các khúc (copy) và ghép audio.
    fps_f = float(Fraction(PROFILES[prof]["fps"] or "60000/1001"))
    ovs = [ov for ov in edl.get("overlays", []) if prof != "vertical" or ov.get("vertical", False)]
    spans = sorted([(float(cv["at"]), float(cv["at"]) + seg_duration(cv)) for cv, _ in covers] +
                   [(float(ov["at"]), float(ov["at"]) + float(ov["duration"])) for ov in ovs])
    cuts, cnt, busy_end = [0.0], 0, 0.0
    for a, b in spans:
        if cnt >= CHUNK_LAYERS and a > busy_end + 0.1:
            cuts.append(round((a + busy_end) / 2 * fps_f) / fps_f)  # giữa khoảng trống, đúng lưới frame
            cnt = 0
        cnt, busy_end = cnt + 1, max(busy_end, b)
    cuts.append(total)
    parts = []
    for k in range(len(cuts) - 1):
        c0, c1 = cuts[k], cuts[k + 1]
        nfr = round(c1 * fps_f) - round(c0 * fps_f)
        part = cache / f"final_part{k:02d}.mp4"
        final_chunk(proj, args, prof, joined, covers, ovs, c0, c1, nfr, part)
        parts.append(part)
        print(f"  pass cuối: khúc {k + 1}/{len(cuts) - 1} ({c0:.1f}–{c1:.1f}s) xong", flush=True)
    plist = cache / "final_parts.txt"
    plist.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(plist), "-i", str(mix),
           "-map", "0:v", "-c:v", "copy", "-map", "1:a", "-af", loud, "-c:a", "aac", "-b:a", "320k", "-ar", "48000",
           "-t", f"{total:.3f}", "-movflags", "+faststart", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=proj)
    if r.returncode != 0:
        sys.exit(f"ffmpeg lỗi khi nối pass cuối (mã {r.returncode}):\n{r.stderr[-2000:]}")
    print(f"Xong: {out}  ({total / 60:.1f} phút, {len(segs)} đoạn, loudness gốc {m['input_i']} LUFS → -14)")


CHUNK_LAYERS = 30  # số cover/overlay tối đa mỗi khúc của pass cuối


def final_chunk(proj, args, prof, joined, covers, ovs, c0, c1, nfr, part):
    """Một khúc [c0, c1) của pass cuối: nền + cover + overlay + phụ đề (chỉ hình). Thời gian trong khúc tính từ 0."""
    W, H = PROFILES[prof]["w"], PROFILES[prof]["h"]

    # Cover/overlay nạp bằng filter `movie=` chứ không qua `-i`: với ffmpeg 9, input `-i` có timestamp dời xa
    # (setpts/itsoffset hàng trăm giây) bị bộ lập lịch đọc lệch nhịp nền -> overlay chỉ hiện ~0.5 s rồi mất.
    def movie(p):
        rel = os.path.relpath(Path(p), proj).replace("\\", "/")
        rel = rel.replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:")
        return f"movie='{rel}'"

    vin, vfc, vlabel, n = ["-ss", f"{c0:.6f}", "-i", str(joined)], [], "0:v", 1
    pix = PROFILES[prof]["pix"]
    for cv, cpath in covers:
        at, dur = float(cv["at"]), seg_duration(cv)
        if not (c0 <= at < c1):
            continue
        at = round(at - c0, 6)
        fi, fo = cv.get("transition_in") == "fade", cv.get("transition_out") == "fade"
        chain = movie(cpath) + ","
        if fi or fo:  # hoà alpha với hình bên dưới
            chain += "format=" + pix.replace("yuv420p", "yuva420p")
            if fi:
                chain += f",fade=t=in:st=0:d={COVER_FADE}:alpha=1"
            if fo:
                chain += f",fade=t=out:st={max(dur - COVER_FADE, 0):.3f}:d={COVER_FADE}:alpha=1"
            chain += ","
        vfc.append(chain + f"setpts=PTS-STARTPTS+{at}/TB[cv{n}]")
        ofmt = "yuv420p10" if pix == "yuv420p10le" else "yuv420"
        vfc.append(f"[{vlabel}][cv{n}]overlay=format={ofmt}:eof_action=pass:enable='between(t,{at},{at + dur})'[v{n}]")
        vlabel, n = f"v{n}", n + 1
    for ov in ovs:
        at = float(ov["at"])
        if not (c0 <= at < c1):
            continue
        at = round(at - c0, 6)
        sc = min(max(float(ov.get("scale", 1.0)), 0.5), 1.0)
        pos = ""
        if sc < 0.999:  # thu nhỏ quanh điểm neo: giữ nguyên điểm anchor của khung
            ax, ay = ov.get("anchor") or [0.5, 0.5]
            sw, sh = int(round(W * sc / 2)) * 2, int(round(H * sc / 2)) * 2
            pos = f":x={round(float(ax) * (W - sw))}:y={round(float(ay) * (H - sh))}"
            vfc.append(f"{movie(proj / ov['src'])},scale={sw}:{sh}:flags=lanczos,setpts=PTS-STARTPTS+{at}/TB[ov{n}]")
        else:
            vfc.append(f"{movie(proj / ov['src'])},scale={W}:{H},setpts=PTS-STARTPTS+{at}/TB[ov{n}]")
        vfc.append(f"[{vlabel}][ov{n}]overlay=eof_action=pass{pos}:enable='between(t,{at},{at + float(ov['duration'])})'[v{n}]")
        vlabel, n = f"v{n}", n + 1
    subs = args.subs
    if subs:
        if not (proj / subs).exists():
            sys.exit(f"Không thấy file phụ đề {subs}. Chạy `vlog subs` trước.")
        fonts = (KIT / "fonts").as_posix().replace(":", "\\:")
        size = 13 if prof == "vertical" else 15  # theo hệ toạ độ 288px của libass
        style = (f"FontName=Be Vietnam Pro,FontSize={size},Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,"
                 f"BorderStyle=1,Outline=1.6,Shadow=0.8,MarginV={40 if prof == 'vertical' else 22}")
        # phụ đề theo giờ timeline: dời PTS về giờ tuyệt đối rồi trả lại
        vfc.append(f"[{vlabel}]setpts=PTS+{c0:.6f}/TB,subtitles={Path(subs).as_posix()}:fontsdir='{fonts}':"
                   f"force_style='{style}',setpts=PTS-STARTPTS[vs]")
        vlabel = "vs"
    cmd = ["ffmpeg", "-v", "error", "-y"] + vin
    if vfc:
        cmd += ["-filter_complex", ";".join(vfc), "-map", f"[{vlabel}]"]
    else:
        cmd += ["-map", "0:v"]
    cmd += (PROFILES[prof]["venc"] or final_encoder()) + ["-pix_fmt", pix, "-frames:v", str(nfr), "-an", str(part)]
    r = subprocess.run(graph_to_file(cmd), capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=proj)
    if r.returncode != 0:
        sys.exit(f"ffmpeg lỗi ở pass cuối, khúc {c0:.1f}–{c1:.1f}s (mã {r.returncode}):\n{r.stderr[-2000:]}")


if __name__ == "__main__":
    main()
