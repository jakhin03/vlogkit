"""QA bản dựng: đối chiếu video đã render với Edit/edl.json để bắt lỗi kỹ thuật trước khi người dùng xem.

Dùng (chạy trong thư mục project, python của venv asr: có numpy/scipy/PIL):
    python C:/VlogKit/scripts/qa_cut.py --edl Edit/edl.json --video Edit/rough_cut.mp4 [--project .] [--out Edit/_qa]
      [--search 4.0]   biên độ dò lệch tiếng, giây mỗi phía (mặc định 4; đủ cho bản trôi tới ~3 s)
      [--no-overlay]   bỏ phần 3 (chậm nhất)
      [--skip-ebur]    bỏ đo loudness
      [--timeline F]   timeline thật do render_edl.py ghi (Edit/.cache/<proxy|final>/timeline.json; mặc định tự tìm proxy rồi final).
                       Có timeline thì ranh giới đoạn, `at` overlay/cover và thời lượng kỳ vọng đều lấy theo số frame thật của từng đoạn.
      [--make-timeline] dựng timeline.json cho bản render HIỆN CÓ (không render lại) từ Edit/.cache/proxy/concat.txt
                       (thứ tự đoạn = EDL video; `duration` = số frame thật / fps) rồi dùng luôn.

Báo cáo: <out>/report.md + qa.json + contact sheet <out>/sheet_transitions_NN.jpg, <out>/sheet_overlays_NN.jpg.
Không ghi gì ngoài thư mục --out. Không đụng Videos/ và Pictures/. ffmpeg chạy -threads 1 (nhẹ máy).

Bốn phần kiểm tra:
  1. A/V SYNC: mỗi đoạn có tiếng gốc nghe được (audio_gain_db > -30, speed ~ 1, không phải ảnh) lấy một cửa sổ ~5 s ở GIỮA đoạn
     (bỏ 0.3 s đầu/cuối), lọc băng 300-3000 Hz, tương quan chéo chuẩn hoá (FFT) với tiếng file nguồn quanh thời điểm kỳ vọng
     in + (t - start) * speed, dò ±--search giây. offset_ms > 0 = tiếng TRỄ so với EDL. Kèm độ tin cậy (NCC đỉnh, tỉ số đỉnh/đỉnh phụ).
     Đồng thời dò vị trí cắt HÌNH thật (nhảy khung hình) gần mỗi ranh giới -> độ lệch hình; skew = tiếng - hình mới là lệch A/V thật.
     Có hồi quy Theil-Sen offset theo thời gian để kết luận trôi (drift).
  2. TRANSITIONS: tại mọi ranh giới đoạn (cộng dồn seg_duration): khung đen, hình đứng (đóng băng) kéo dài > 0.3 s không do freeze/ảnh,
     nhảy sáng/bão hoà giữa hai đoạn, tiếng click (gai sai phân mẫu), nhảy âm lượng > 6 dB. Contact sheet các ranh giới bị cờ.
  3. OVERLAYS: mỗi overlay lấy mẫu khung ProRes alpha; điểm ảnh alpha cao phải khớp màu với khung đã render. Cờ overlay hiện thiếu/cụt.
  4. CƠ BẢN: thời lượng hình vs tiếng vs EDL, độ phân giải/fps, loudness ebur128.
"""
import argparse
import bisect
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from scipy import signal, stats

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif"}
SR = 8000          # tần số lấy mẫu để dò lệch tiếng
BAND = (300, 3000)  # băng lời nói
EDGE = 0.3         # bỏ đầu/cuối đoạn
WIN = 5.0          # độ dài cửa sổ tương quan tối đa

# ngưỡng
OFF_FLAG_MS = 45.0
CONF_MIN = 0.12    # NCC đỉnh tối thiểu để tin
PSR_MIN = 1.25     # đỉnh / đỉnh phụ (ngoài ±25 ms)
BLACK_Y = 14.0     # luma trung bình (0-255) coi là đen
FREEZE_DIFF = 0.06  # sai khác trung bình giữa 2 khung (0-255) coi là trùng
FREEZE_MIN_S = 0.3
LUMA_JUMP = 40.0
SAT_JUMP = 0.16
LOUD_JUMP_DB = 6.0
CLICK_ABS = 0.10   # sai phân tối thiểu (so với full-scale)
CLICK_RATIO = 3.0
OV_EDGE = 0.3      # bỏ đầu/cuối overlay khi so (hiệu ứng vào/ra)
OV_ALPHA_MIN = 64  # pixel overlay có alpha >= ngưỡng này mới tính (trọng số theo alpha)
OV_SHIFT = 3       # px (ở 960x540) dung sai chuyển động cho vòng/callout mỏng
OV_VIS = 0.5       # điểm khớp tối thiểu của một mẫu để coi là "thấy"


def log(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- tiện ích ffmpeg
def run(cmd, binary=False):
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))[:300]}\n{r.stderr.decode('utf-8', 'replace')[-800:]}")
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


def ffprobe(path):
    return json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]))


def decode_audio(path, ss=None, dur=None, sr=SR):
    """PCM mono float32 [-1,1] từ file bất kỳ; rỗng nếu không có audio."""
    cmd = ["ffmpeg", "-v", "error", "-threads", "1"]
    if ss is not None:
        cmd += ["-ss", f"{max(ss, 0):.4f}"]
    cmd += ["-i", str(path)]
    if dur is not None:
        cmd += ["-t", f"{dur:.4f}"]
    cmd += ["-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"]
    try:
        raw = run(cmd, binary=True)
    except RuntimeError:
        return np.zeros(0, np.float32)
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0


def seg_duration(seg):
    return (float(seg["out"]) - float(seg["in"])) / float(seg.get("speed", 1.0)) + float(seg.get("freeze", 0))


def make_timeline(proj, vids, cache_dir, fps=30000 / 1001):
    """Dựng timeline.json từ concat.txt của lần render đã có (mỗi `duration` = số frame thật của đoạn / fps)."""
    lst = cache_dir / "concat.txt"
    durs = [float(m) for m in re.findall(r"^duration\s+([\d.]+)", lst.read_text(encoding="utf-8"), re.M)]
    if len(durs) != len(vids):
        raise RuntimeError(f"concat.txt có {len(durs)} đoạn, EDL có {len(vids)}: không phải cùng một lần render")
    segs, e, a = [], 0.0, 0.0
    for seg, d in zip(vids, durs):
        segs.append({"id": seg.get("id", ""), "edl_start": e, "start": a, "dur": d})
        e += seg_duration(seg)
        a += d
    tl = {"fps": fps, "total": a, "segments": segs}
    (cache_dir / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=1), encoding="utf-8")
    return tl


def find_timeline(proj, arg):
    cands = [Path(arg)] if arg else [proj / "Edit" / ".cache" / k / "timeline.json" for k in ("proxy", "final")]
    for c in cands:
        c = c if c.is_absolute() else proj / c
        if c.exists():
            return c
    return None


def is_image(seg):
    return Path(seg["src"]).suffix.lower() in IMAGE_EXT


def fmt_t(t):
    t = max(t, 0)
    return f"{int(t // 60)}:{t % 60:05.2f}"


# ---------------------------------------------------------------- phần 1: A/V sync
_bp = signal.butter(4, BAND, btype="band", fs=SR, output="sos")


def bandpass(x):
    if len(x) < 64:
        return x
    return signal.sosfiltfilt(_bp, x).astype(np.float32)


def xcorr_offset(rend, src, src_start_off):
    """Tìm rend trong src. Trả về (shift_s so với vị trí kỳ vọng, ncc đỉnh, tỉ số đỉnh/phụ).
    src_start_off = vị trí (s) trong src tại đó rend được kỳ vọng bắt đầu."""
    n, m = len(rend), len(src)
    if m < n + 8 or n < SR:
        return None
    r = rend - rend.mean()
    num = signal.fftconvolve(src, r[::-1], mode="valid")  # độ dài m-n+1
    e = np.concatenate([[0], np.cumsum(src.astype(np.float64) ** 2)])
    es = e[n:] - e[:-n]
    ncc = num / (np.sqrt(np.maximum(es, 1e-9)) * (np.linalg.norm(r) + 1e-9))
    k = int(np.argmax(ncc))
    peak = float(ncc[k])
    guard = int(0.025 * SR)
    mask = np.ones_like(ncc, bool)
    mask[max(k - guard, 0):k + guard + 1] = False
    second = float(ncc[mask].max()) if mask.any() else 0.0
    psr = peak / max(second, 1e-6)
    return k / SR - src_start_off, peak, psr


def sync_one(proj, seg, start, rend8, M):
    """Đo lệch cho một đoạn. Trả về dict hoặc None nếu bỏ qua."""
    dur = seg_duration(seg)
    if is_image(seg) or abs(float(seg.get("speed", 1.0)) - 1.0) > 0.01 or float(seg.get("audio_gain_db", 0)) <= -30:
        return None
    body = dur - float(seg.get("freeze", 0))
    w = min(WIN, body - 2 * EDGE)
    if w < 1.5:
        return None
    t0 = start + EDGE + (body - 2 * EDGE - w) / 2
    src_t0 = float(seg["in"]) + (t0 - start)
    a, b = int(t0 * SR), int((t0 + w) * SR)
    rend = rend8[a:b]
    if len(rend) < w * SR * 0.9:
        return None
    s_start = max(src_t0 - M, 0.0)
    src = decode_audio(proj / seg["src"], ss=s_start, dur=w + (src_t0 - s_start) + M)
    if len(src) < len(rend) + 8:
        return None
    # chuẩn hoá: bỏ đoạn lặng (rend gần như không tiếng thì tin cậy thấp, để NCC tự phản ánh)
    res = xcorr_offset(bandpass(rend), bandpass(src), src_t0 - s_start)
    if res is None:
        return None
    shift, ncc, psr = res
    ok = ncc >= CONF_MIN and psr >= PSR_MIN
    return {"id": seg.get("id", ""), "t": round(t0 + w / 2, 2), "start": round(start, 3), "win": round(w, 2),
            "offset_ms": round(-shift * 1000, 1), "ncc": round(ncc, 3), "psr": round(psr, 2), "ok": bool(ok),
            "rms_db": round(20 * np.log10(float(np.sqrt(np.mean(rend ** 2))) + 1e-9), 1)}


def run_sync(proj, vids, starts, rend8, M):
    log(f"[1/4] A/V sync: {len(vids)} đoạn, dò ±{M:.1f}s ...")
    out, jobs = [], []
    with ThreadPoolExecutor(2) as ex:
        for seg, st in zip(vids, starts):
            jobs.append(ex.submit(sync_one, proj, seg, st, rend8, M))
        for j in jobs:
            r = j.result()
            if r:
                out.append(r)
    return out


def trend(points, total):
    """Hồi quy Theil-Sen offset (ms) theo thời gian (phút) trên các điểm tin cậy."""
    good = [p for p in points if p["ok"] and p["ncc"] >= 0.2]
    if len(good) < 6:
        return None
    t = np.array([p["t"] / 60 for p in good])
    y = np.array([p["offset_ms"] for p in good])
    slope, icpt, lo, hi = stats.theilslopes(y, t)
    pred = slope * t + icpt
    ss_res = float(np.sum((y - pred) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2)) + 1e-9
    nseg = len(good)
    return {"n": nseg, "slope_ms_per_min": round(float(slope), 1), "ci": [round(float(lo), 1), round(float(hi), 1)],
            "intercept_ms": round(float(icpt), 1), "r2": round(1 - ss_res / ss_tot, 3),
            "drift_total_ms": round(float(slope) * total / 60, 0),
            "first_ms": round(float(np.median(y[:max(nseg // 10, 3)])), 0),
            "last_ms": round(float(np.median(y[-max(nseg // 10, 3):])), 0)}


# ---------------------------------------------------------------- phần 2: hình + chuyển cảnh
def scan_video(video, w, h, fps, nframes_hint):
    """Giải mã cả video ở 96x54, trả về mảng luma TB, bão hoà TB, sai khác khung liền kề (0-255)."""
    W, H = 96, 54
    fs = W * H * 3
    cmd = ["ffmpeg", "-v", "error", "-threads", "1", "-i", str(video), "-an", "-vf", f"scale={W}:{H}:flags=area,format=rgb24",
           "-f", "rawvideo", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=fs * 256)
    Y, S, D = [], [], []
    prev = None
    while True:
        buf = p.stdout.read(fs * 256)
        if not buf:
            break
        n = len(buf) // fs
        if n == 0:
            break
        fr = np.frombuffer(buf[:n * fs], np.uint8).reshape(n, H, W, 3).astype(np.float32)
        luma = fr @ np.array([0.299, 0.587, 0.114], np.float32)
        mx, mn = fr.max(-1), fr.min(-1)
        sat = ((mx - mn) / np.maximum(mx, 1)).mean((1, 2))
        Y.append(luma.mean((1, 2)))
        S.append(sat)
        seq = luma if prev is None else np.concatenate([prev[None], luma])
        d = np.abs(np.diff(seq, axis=0)).mean((1, 2))
        D.append(d if prev is not None else np.concatenate([[0.0], d]))
        prev = luma[-1]
    p.wait()
    return np.concatenate(Y), np.concatenate(S), np.concatenate(D)


def detect_cuts(D, fps):
    """Danh sách chỉ số khung có cắt cứng (nhảy sai khác lớn so với xung quanh)."""
    med = signal.medfilt(D, 31) if len(D) > 31 else D
    cand = np.where((D > 9.0) & (D > 5 * med + 3))[0]
    return cand


def match_cuts(starts, cuts, fps, reach=0.6):
    """Với mỗi ranh giới, tìm cắt hình thật gần (kỳ vọng + độ lệch đang chạy). Trả về list độ lệch hình (s) hoặc None."""
    res, run_off = [], 0.0
    ct = cuts / fps
    for st in starts:
        if st <= 0.5:
            res.append(None)
            continue
        exp = st + run_off
        if len(ct) == 0:
            res.append(None)
            continue
        j = int(np.argmin(np.abs(ct - exp)))
        if abs(ct[j] - exp) <= reach:
            off = float(ct[j] - st)
            res.append(off)
            run_off = off
        else:
            res.append(None)
    return res


def audio_boundary_stats(a48, t, sr=48000):
    """Click + nhảy loudness tại thời điểm t (giây) trên tiếng 48 kHz đã render."""
    i = int(t * sr)
    lo, hi = max(i - sr // 4, 1), min(i + sr // 4, len(a48) - 1)
    if hi - lo < sr // 8:
        return None
    seg = a48[lo:hi].astype(np.float32) / 32768.0
    d = np.abs(np.diff(seg))
    c = i - lo
    guard = int(0.02 * sr)
    ref = np.concatenate([d[:max(c - guard, 0)], d[c + guard:]])
    ref_p = float(np.percentile(ref, 99.5)) if len(ref) else 1e-6
    near = d[max(c - int(0.006 * sr), 0):c + int(0.006 * sr)]
    peak = float(near.max()) if len(near) else 0.0
    ratio = peak / max(ref_p, 1e-5)
    # loudness 0.4 s trước/sau (RMS sau lọc cao 100 Hz)
    def rms_db(x):
        return 20 * np.log10(np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-9) if len(x) else -120.0
    nb = int(0.4 * sr)
    pre = a48[max(i - nb - int(0.05 * sr), 0):max(i - int(0.05 * sr), 0)].astype(np.float32) / 32768.0
    post = a48[i + int(0.05 * sr):i + int(0.05 * sr) + nb].astype(np.float32) / 32768.0
    return {"click_peak": round(peak, 3), "click_ratio": round(ratio, 1),
            "pre_db": round(float(rms_db(pre)), 1), "post_db": round(float(rms_db(post)), 1)}


def run_transitions(vids, starts, Y, S, D, fps, a48, cuts_off, durs):
    log(f"[2/4] Chuyển cảnh: {len(starts) - 1} ranh giới ...")
    rows = []
    n = len(Y)
    for i in range(1, len(vids)):
        st = starts[i]
        seg, prev = vids[i], vids[i - 1]
        voff = cuts_off[i]
        tc = st + (voff or 0.0)  # thời điểm cắt thực (nếu dò được)
        f = int(round(tc * fps))
        if f < 6 or f + 6 >= n:
            continue
        r = {"i": i, "t": round(st, 2), "t_real": round(tc, 3), "before": prev.get("id", ""), "after": seg.get("id", ""),
             "flags": [], "video_off_ms": None if voff is None else round(voff * 1000, 0)}
        xf = seg.get("xfade_type") if float(seg.get("xfade", 0)) > 0 else None
        # đen: ±0.25 s quanh ranh giới
        a, b = max(f - int(0.25 * fps), 0), min(f + int(0.25 * fps), n)
        black = np.where(Y[a:b] < BLACK_Y)[0]
        # nguồn tối thật (cả hai phía đều tối) vẫn cờ nhưng ghi chú
        if len(black) and xf != "fadeblack":
            r["flags"].append(f"BLACK {len(black)} khung (luma min {Y[a:b].min():.0f})")
        # nhảy sáng / bão hoà: trung vị 0.5 s mỗi phía (chừa 3 khung sát cắt)
        pre_y, post_y = np.median(Y[f - 3 - int(0.5 * fps):f - 3]), np.median(Y[f + 3:f + 3 + int(0.5 * fps)])
        pre_s, post_s = np.median(S[f - 3 - int(0.5 * fps):f - 3]), np.median(S[f + 3:f + 3 + int(0.5 * fps)])
        r["luma"] = [round(float(pre_y), 0), round(float(post_y), 0)]
        r["sat"] = [round(float(pre_s), 2), round(float(post_s), 2)]
        dev = lambda s: "iPhone" if "IP17" in s or "IP18" in s else ("Pocket3" if "Pocket" in s else "?")
        r["dev"] = [dev(prev["src"]), dev(seg["src"])]
        if abs(post_y - pre_y) > LUMA_JUMP or abs(post_s - pre_s) > SAT_JUMP:
            r["flags"].append(f"COLOR luma {pre_y:.0f}->{post_y:.0f}, sat {pre_s:.2f}->{post_s:.2f} ({r['dev'][0]}->{r['dev'][1]})")
        a48s = audio_boundary_stats(a48, tc)
        if a48s:
            r.update(a48s)
            if a48s["click_peak"] > CLICK_ABS and a48s["click_ratio"] > CLICK_RATIO:
                r["flags"].append(f"CLICK peak {a48s['click_peak']:.2f} (x{a48s['click_ratio']:.0f} so với xung quanh)")
            if abs(a48s["post_db"] - a48s["pre_db"]) > LOUD_JUMP_DB and min(a48s["pre_db"], a48s["post_db"]) > -50:
                r["flags"].append(f"LOUD {a48s['pre_db']:.0f}->{a48s['post_db']:.0f} dB")
        rows.append(r)

    # đóng băng: chạy các khung gần như trùng nhau
    frozen = []
    still = np.concatenate([[False], D[1:] < FREEZE_DIFF])
    intended = []  # [a,b) giây
    for seg, st, dur in zip(vids, starts, durs):
        if is_image(seg):
            intended.append((st, st + dur))
        elif float(seg.get("freeze", 0)) > 0:
            intended.append((st + dur - float(seg["freeze"]) - 0.1, st + dur + 0.1))
    k = 0
    minf = int(FREEZE_MIN_S * fps)
    while k < n:
        if still[k]:
            j = k
            while j < n and still[j]:
                j += 1
            if j - k >= minf:
                t0, t1 = k / fps, j / fps
                ok = any(t0 >= a - 0.2 and t1 <= b + 0.2 for a, b in intended)
                frozen.append({"t0": round(t0, 2), "t1": round(t1, 2), "dur": round(t1 - t0, 2), "intended": ok})
            k = j
        else:
            k += 1
    # khung đen ngoài ranh giới (quét toàn video)
    blk = np.where(Y < BLACK_Y)[0]
    black_runs, k = [], 0
    while k < len(blk):
        j = k
        while j + 1 < len(blk) and blk[j + 1] == blk[j] + 1:
            j += 1
        black_runs.append((blk[k] / fps, (blk[j] + 1) / fps))
        k = j + 1
    return rows, frozen, black_runs


def grab_frame(video, t, size=(320, 180)):
    raw = run(["ffmpeg", "-v", "error", "-threads", "1", "-ss", f"{max(t, 0):.3f}", "-i", str(video), "-frames:v", "1",
               "-vf", f"scale={size[0]}:{size[1]}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], binary=True)
    if len(raw) < size[0] * size[1] * 3:
        return None
    return np.frombuffer(raw, np.uint8).reshape(size[1], size[0], 3)


def font(size):
    from PIL import ImageFont
    for p in ("C:/Windows/Fonts/ARIALN.TTF", "C:/Windows/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            pass
    return ImageFont.load_default()


def make_sheet(items, path_prefix, cols=3, fps_tag=""):
    """items: list of (label, [PIL-able arrays]) -> các sheet; mỗi item là 1 hàng-ô gồm các ảnh cạnh nhau."""
    from PIL import Image, ImageDraw
    if not items:
        return []
    f = font(15)
    per = 18
    outs = []
    for sheet_i in range(0, len(items), per):
        chunk = items[sheet_i:sheet_i + per]
        nimg = max(len(im) for _, im in chunk)
        cw, ch = 320 * nimg + 6 * (nimg - 1), 180 + 22
        rows = (len(chunk) + cols - 1) // cols
        img = Image.new("RGB", (cols * (cw + 10) + 10, rows * (ch + 10) + 10), (24, 24, 24))
        d = ImageDraw.Draw(img)
        for n, (label, ims) in enumerate(chunk):
            x, y = 10 + (n % cols) * (cw + 10), 10 + (n // cols) * (ch + 10)
            d.text((x, y), label, fill=(255, 220, 90), font=f)
            for k, a in enumerate(ims):
                if a is None:
                    continue
                img.paste(Image.fromarray(a), (x + k * 326, y + 22))
        p = f"{path_prefix}_{sheet_i // per + 1:02d}.jpg"
        img.save(p, quality=82)
        outs.append(p)
    return outs


# ---------------------------------------------------------------- phần 3: overlay
def overlay_frames(path, t0, dur, rate, W, H):
    """Giải mã khung RGBA của file overlay từ t0, `rate` khung/giây, tối đa dur giây."""
    cmd = ["ffmpeg", "-v", "error", "-threads", "1", "-ss", f"{t0:.3f}", "-i", str(path), "-t", f"{dur:.3f}",
           "-vf", f"fps={rate},scale={W}:{H},format=rgba", "-f", "rawvideo", "-"]
    raw = run(cmd, binary=True)
    n = len(raw) // (W * H * 4)
    return np.frombuffer(raw[:n * W * H * 4], np.uint8).reshape(n, H, W, 4) if n else np.zeros((0, H, W, 4), np.uint8)


def run_overlays(proj, edl, video, W, H, total, remap=lambda x: float(x)):
    ovs = edl.get("overlays", [])
    log(f"[3/4] Overlay: {len(ovs)} cái ...")
    rate, rows = 4, []
    sw, sh = 960, 540  # so sánh ở nửa độ phân giải cho nhẹ
    for ov in ovs:
        path = proj / ov["src"]
        at, dur = remap(ov["at"]), float(ov["duration"])
        row = {"id": ov.get("id", ""), "src": ov["src"], "at": at, "duration": dur, "flags": []}
        if not path.exists():
            row["flags"].append("THIẾU FILE overlay")
            rows.append(row)
            continue
        try:
            info = ffprobe(path)
            ovlen = float(info["format"].get("duration", dur))
        except Exception:
            ovlen = dur
        row["file_len"] = round(ovlen, 2)
        if ovlen < dur - 0.15:
            row["flags"].append(f"FILE NGẮN HƠN duration ({ovlen:.2f}s < {dur:.2f}s): hết file là overlay biến mất")
        vis_dur = min(dur, ovlen, max(total - at, 0))
        if vis_dur < 0.2:
            rows.append(row)
            continue
        # bỏ 0.3 s đầu/cuối: đồ hoạ động (vòng, callout, chữ động) đang chạy hiệu ứng vào/ra
        off = min(OV_EDGE, vis_dur / 4)
        n = max(int((vis_dur - 2 * off) * rate), 1)
        try:
            of = overlay_frames(path, off, n / rate, rate, sw, sh)
            rf_raw = run(["ffmpeg", "-v", "error", "-threads", "1", "-ss", f"{at + off:.3f}", "-i", str(video), "-t", f"{n / rate:.3f}",
                          "-vf", f"fps={rate},scale={sw}:{sh}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], binary=True)
        except RuntimeError as e:
            row["flags"].append(f"LỖI ĐỌC: {str(e)[-120:]}")
            rows.append(row)
            continue
        nf = len(rf_raw) // (sw * sh * 3)
        rf = np.frombuffer(rf_raw[:nf * sw * sh * 3], np.uint8).reshape(nf, sh, sw, 3)
        m = min(len(of), nf)
        scores, ts = [], []
        for k in range(m):
            a = of[k, :, :, 3]
            msk = a > OV_ALPHA_MIN
            if msk.sum() < 150:
                continue
            # vòng/callout mỏng và đang chuyển động: so màu với lân cận ±OV_SHIFT px (lấy khác biệt nhỏ nhất),
            # dung sai nới theo độ trong (pixel mờ trộn với nền nên lệch màu nhiều hơn), điểm trọng số theo alpha
            ys, xs = np.where(msk)
            y0, y1 = max(ys.min() - OV_SHIFT, 0), ys.max() + OV_SHIFT + 1
            x0, x1 = max(xs.min() - OV_SHIFT, 0), xs.max() + OV_SHIFT + 1
            ovc = of[k, y0:y1, x0:x1, :3].astype(np.int16)
            rfc = rf[k, y0:y1, x0:x1].astype(np.int16)
            best = None
            for dy in (-OV_SHIFT, 0, OV_SHIFT):
                for dx in (-OV_SHIFT, 0, OV_SHIFT):
                    dd = np.abs(ovc - np.roll(rfc, (dy, dx), (0, 1))).max(-1)
                    best = dd if best is None else np.minimum(best, dd)
            mc = msk[y0:y1, x0:x1]
            aw = a[y0:y1, x0:x1][mc].astype(np.float32)
            tol = 40 + 0.6 * (255 - aw)
            scores.append(float(((best[mc] < tol) * aw).sum() / aw.sum()))
            ts.append(round(off + k / rate, 2))
        row["samples"] = len(scores)
        if not scores:
            row["note"] = "không có điểm ảnh đục để so (overlay trong suốt/mờ) - bỏ qua"
            rows.append(row)
            continue
        sc = np.array(scores)
        vis = sc > OV_VIS
        row["visible_ratio"] = round(float(vis.mean()), 2)
        row["match_mean"] = round(float(sc.mean()), 2)
        if vis.mean() < 0.5:
            row["flags"].append(f"KHÔNG THẤY trong render ({vis.sum()}/{len(vis)} mẫu khớp, match {sc.mean():.2f})")
        elif (~vis).sum() >= 2 and not vis[-1] and vis[:max(len(vis) // 2, 1)].all() and len(vis) >= 3:  # 1 mẫu cuối hụt = overlay tự fade-out, bỏ qua
            # mất ở cuối trong khi lúc đầu còn: có thể cụt (hoặc overlay tự fade, xem frame)
            first_bad = ts[int(np.argmax(~vis))]
            row["flags"].append(f"CỤT: mất từ ~{first_bad:.1f}s/{vis_dur:.1f}s ({vis.sum()}/{len(vis)} mẫu khớp)")
        elif vis.mean() < 0.8:
            row["flags"].append(f"HIỆN KHÔNG ĐỦ: {vis.sum()}/{len(vis)} mẫu khớp")
        rows.append(row)
    return rows


# ---------------------------------------------------------------- phần 4: cơ bản
def run_ebur(video):
    log("[4/4] Loudness ebur128 ...")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-threads", "1", "-nostats", "-i", str(video), "-vn", "-af",
                        "ebur128=peak=true", "-f", "null", "-"], capture_output=True)
    txt = r.stderr.decode("utf-8", "replace")
    tail = txt[txt.rfind("Summary:"):]
    g = lambda pat: (re.search(pat, tail) or [None, None])[1]
    return {"integrated_lufs": g(r"I:\s+(-?[\d.]+) LUFS"), "lra": g(r"LRA:\s+([\d.]+) LU"),
            "true_peak_dbfs": g(r"Peak:\s+(-?[\d.]+) dBFS")}


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="QA bản dựng so với EDL")
    ap.add_argument("--edl", required=True)
    ap.add_argument("--video", required=True)
    ap.add_argument("--project", default=".")
    ap.add_argument("--out", default=None)
    ap.add_argument("--search", type=float, default=4.0)
    ap.add_argument("--no-overlay", action="store_true")
    ap.add_argument("--skip-ebur", action="store_true")
    ap.add_argument("--timeline", default=None)
    ap.add_argument("--make-timeline", action="store_true")
    args = ap.parse_args()
    t_start = time.time()
    proj = Path(args.project).resolve()
    video = Path(args.video)
    if not video.is_absolute():
        video = proj / video
    edl_path = Path(args.edl)
    if not edl_path.is_absolute():
        edl_path = proj / edl_path
    out = Path(args.out) if args.out else proj / "Edit" / "_qa"
    if not out.is_absolute():
        out = proj / out
    out.mkdir(parents=True, exist_ok=True)

    edl = json.loads(edl_path.read_text(encoding="utf-8"))
    vids = edl["video"]
    starts, t = [], 0.0
    for s in vids:
        starts.append(t)
        t += seg_duration(s)
    total = t
    durs = [seg_duration(s) for s in vids]
    remap = lambda x: float(x)
    if args.make_timeline:
        cd = proj / "Edit" / ".cache" / ("final" if "final" in video.name.lower() or "4k" in video.name.lower() else "proxy")
        make_timeline(proj, vids, cd)
        log(f"Đã ghi {cd / 'timeline.json'}")
    tlp = find_timeline(proj, args.timeline)
    if tlp:
        tl = json.loads(tlp.read_text(encoding="utf-8"))
        if len(tl["segments"]) != len(vids):
            sys.exit(f"Lỗi: timeline {tlp} có {len(tl['segments'])} đoạn, EDL có {len(vids)}")
        edl_starts = [x["edl_start"] for x in tl["segments"]]
        starts = [x["start"] for x in tl["segments"]]
        durs = [x["dur"] for x in tl["segments"]]
        total = float(tl["total"])

        def remap(x):  # giống remap của render_edl.py
            x = float(x)
            i = max(0, bisect.bisect_right(edl_starts, x) - 1)
            return starts[i] + (x - edl_starts[i])
        log(f"Timeline thật: {tlp} (lệch tối đa so với EDL thô {max(abs(a - b) for a, b in zip(starts, edl_starts)) * 1000:.0f} ms)")
    else:
        log("Không có timeline.json: so với thời gian EDL thô (có thể báo trôi giả ~0.3 s cuối video)")

    # --- cơ bản (probe)
    info = ffprobe(video)
    vs = next(s for s in info["streams"] if s["codec_type"] == "video")
    as_ = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    num, _, den = vs["avg_frame_rate"].partition("/")
    fps = float(num) / float(den or 1)
    W, H = int(vs["width"]), int(vs["height"])
    vdur = float(vs.get("duration") or info["format"]["duration"])
    adur = float(as_["duration"]) if as_ and as_.get("duration") else None
    basic = {"video": str(video), "res": f"{W}x{H}", "fps": round(fps, 3), "vcodec": vs["codec_name"],
             "video_dur": round(vdur, 3), "audio_dur": adur, "edl_dur": round(total, 3), "timeline": str(tlp) if tlp else None, "n_segments": len(vids),
             "edl_res": f"{edl['timeline']['width']}x{edl['timeline']['height']}", "edl_fps": edl["timeline"].get("fps")}
    log(f"Video {W}x{H} {fps:.3f}fps {vdur:.1f}s; EDL {total:.1f}s, {len(vids)} đoạn")

    # --- giải mã nền
    log("Giải mã tiếng 8k/48k ...")
    rend8 = decode_audio(video, sr=SR)
    a48 = (decode_audio(video, sr=48000) * 32768).astype(np.int16)
    log("Quét hình (96x54) ...")
    Y, S, D = scan_video(video, W, H, fps, int(vdur * fps))
    log(f"  {len(Y)} khung")

    # --- 1
    sync = run_sync(proj, vids, starts, rend8, args.search)
    tr = trend(sync, total)

    # --- 2
    cuts = detect_cuts(D, fps)
    voffs = match_cuts(starts, cuts, fps)
    rows, frozen, black_runs = run_transitions(vids, starts, Y, S, D, fps, a48, voffs, durs)
    # skew A/V: offset tiếng (+trễ) - offset hình (+trễ) tại cùng đoạn
    vo = {r["after"]: r["video_off_ms"] for r in rows if r["video_off_ms"] is not None}
    skew = []
    for p in sync:
        if p["ok"] and p["id"] in vo and vo[p["id"]] is not None:
            skew.append({"id": p["id"], "t": p["t"], "audio_ms": p["offset_ms"], "video_ms": vo[p["id"]],
                         "skew_ms": round(p["offset_ms"] - vo[p["id"]], 1)})
    vtr = None
    vp = [(r["t"], r["video_off_ms"]) for r in rows if r["video_off_ms"] is not None]
    if len(vp) >= 6:
        tt = np.array([a / 60 for a, _ in vp]); yy = np.array([b for _, b in vp])
        sl, ic, _, _ = stats.theilslopes(yy, tt)
        vtr = {"n": len(vp), "slope_ms_per_min": round(float(sl), 1), "first_ms": round(float(np.median(yy[:max(len(yy) // 10, 3)])), 0),
               "last_ms": round(float(np.median(yy[-max(len(yy) // 10, 3):])), 0)}

    flagged = [r for r in rows if r["flags"]]
    sheets_tr = []
    if flagged:
        log(f"  tạo contact sheet cho {min(len(flagged), 54)}/{len(flagged)} ranh giới bị cờ ...")
        items = []
        for r in flagged[:54]:
            tc = r["t_real"]
            ims = [grab_frame(video, tc - 0.12), grab_frame(video, tc + 0.12)]
            items.append((f"{fmt_t(r['t'])} #{r['i']} {r['before'][:12]}|{r['after'][:12]} {' '.join(f.split()[0] for f in r['flags'])}", ims))
        sheets_tr = make_sheet(items, str(out / "sheet_transitions"), cols=2)

    # --- 3
    ov_rows, sheets_ov = [], []
    if not args.no_overlay:
        ov_rows = run_overlays(proj, edl, video, W, H, vdur, remap)
        bad = [o for o in ov_rows if o["flags"]]
        if bad:
            items = []
            for o in bad[:36]:
                end = o["at"] + min(o["duration"], o.get("file_len", o["duration"]))
                items.append((f"{o['id'][:30]} {fmt_t(o['at'])} +{o['duration']}s", [grab_frame(video, o["at"] + 0.3), grab_frame(video, o["at"] + o["duration"] * 0.5),
                                                                                    grab_frame(video, end - 0.4)]))
            sheets_ov = make_sheet(items, str(out / "sheet_overlays"), cols=1)

    ebur = {} if args.skip_ebur else run_ebur(video)

    # --- kết luận
    verdict = []
    ddur = vdur - total
    if abs(ddur) > 0.1:
        verdict.append(f"FAIL  thời lượng video {vdur:.2f}s khác EDL {total:.2f}s ({ddur:+.2f}s)")
    if adur and abs(adur - vdur) > 0.15:
        verdict.append(f"WARN  tiếng {adur:.2f}s vs hình {vdur:.2f}s (lệch {adur - vdur:+.2f}s)")
    if tr:
        if abs(tr["drift_total_ms"]) > 100 or abs(tr["last_ms"] - tr["first_ms"]) > 150:
            verdict.append(f"FAIL  TIẾNG TRÔI so với EDL: {tr['first_ms']:+.0f} ms đầu -> {tr['last_ms']:+.0f} ms cuối "
                           f"({tr['slope_ms_per_min']:+.0f} ms/phút, ~{tr['slope_ms_per_min'] * total / 60 / max(len(vids), 1):+.0f} ms/đoạn, R2 {tr['r2']})")
        else:
            verdict.append(f"OK    tiếng không trôi ({tr['first_ms']:+.0f} -> {tr['last_ms']:+.0f} ms, {tr['slope_ms_per_min']:+.1f} ms/phút)")
    else:
        verdict.append("WARN  không đủ điểm tin cậy để kết luận trôi tiếng")
    if skew:
        sk = np.array([s["skew_ms"] for s in skew])
        if abs(np.median(sk)) > OFF_FLAG_MS:
            verdict.append(f"FAIL  lệch A/V (tiếng - hình) trung vị {np.median(sk):+.0f} ms trên {len(sk)} đoạn")
        else:
            verdict.append(f"OK    A/V skew trung vị {np.median(sk):+.0f} ms ({len(sk)} đoạn)")
    bad_sync = [p for p in sync if p["ok"] and abs(p["offset_ms"]) > OFF_FLAG_MS]
    if bad_sync and not (tr and abs(tr["drift_total_ms"]) > 100):
        verdict.append(f"WARN  {len(bad_sync)} đoạn lệch tiếng > {OFF_FLAG_MS:.0f} ms")
    fz = [f for f in frozen if not f["intended"]]
    if fz:
        verdict.append(f"WARN  {len(fz)} chỗ hình đứng > {FREEZE_MIN_S}s không phải freeze/ảnh")
    cnt = lambda k: sum(1 for r in rows for f in r["flags"] if f.startswith(k))
    for k, name in (("BLACK", "khung đen"), ("COLOR", "nhảy màu"), ("CLICK", "click tiếng"), ("LOUD", "nhảy âm lượng")):
        if cnt(k):
            verdict.append(f"WARN  {cnt(k)} ranh giới có {name}")
    ovb = [o for o in ov_rows if o["flags"]]
    if ovb:
        verdict.append(f"WARN  {len(ovb)}/{len(ov_rows)} overlay bị cờ")
    if ebur.get("integrated_lufs"):
        v = float(ebur["integrated_lufs"])
        verdict.append(("OK    " if abs(v + 14) <= 1.5 else "WARN  ") + f"loudness {v} LUFS (đích -14), true peak {ebur.get('true_peak_dbfs')} dBFS")

    # --- ghi báo cáo
    runtime = time.time() - t_start
    L = [f"# QA: {video.name} vs {edl_path.name}", "",
         f"Chạy {time.strftime('%Y-%m-%d %H:%M')} trong {runtime / 60:.1f} phút. Offset dương = TRỄ so với EDL.", "", "## Kết luận", ""]
    L += [f"- {v}" for v in verdict]
    L += ["", "## 4. Cơ bản", "", "```", json.dumps({**basic, "ebur128": ebur}, ensure_ascii=False, indent=1), "```", "",
          "## 1. A/V sync", ""]
    if tr:
        L += [f"Theil-Sen trên {tr['n']} đoạn tin cậy (NCC >= 0.2): **{tr['slope_ms_per_min']:+.1f} ms/phút** (CI {tr['ci'][0]:+.0f}..{tr['ci'][1]:+.0f}), "
              f"R2 {tr['r2']}, trôi tổng {tr['drift_total_ms']:+.0f} ms trên {total / 60:.1f} phút; trung vị 10% đầu {tr['first_ms']:+.0f} ms, 10% cuối {tr['last_ms']:+.0f} ms."]
    if vtr:
        L += [f"Hình (vị trí cắt thật so với EDL, {vtr['n']} cắt): {vtr['slope_ms_per_min']:+.1f} ms/phút; đầu {vtr['first_ms']:+.0f} ms, cuối {vtr['last_ms']:+.0f} ms."]
    if skew:
        sk = np.array([s["skew_ms"] for s in skew])
        L += [f"A/V skew (tiếng - hình) tại {len(sk)} đoạn: trung vị {np.median(sk):+.0f} ms, p10..p90 {np.percentile(sk, 10):+.0f}..{np.percentile(sk, 90):+.0f} ms."]
    L += ["", f"Đo được {sum(1 for p in sync if p['ok'])}/{len(sync)} đoạn tin cậy (NCC >= {CONF_MIN}, tỉ số đỉnh >= {PSR_MIN}). "
          f"Trôi theo thời gian (10 nhóm):", "", "| thời gian | n | offset trung vị (ms) | min..max |", "|---|---|---|---|"]
    good = [p for p in sync if p["ok"]]
    if good:
        for grp in np.array_split(np.array(good, dtype=object), min(10, len(good))):
            ys = [p["offset_ms"] for p in grp]
            L.append(f"| {fmt_t(grp[0]['t'])}-{fmt_t(grp[-1]['t'])} | {len(grp)} | {np.median(ys):+.0f} | {min(ys):+.0f}..{max(ys):+.0f} |")
    L += ["", "Đoạn lệch > 45 ms (tin cậy), tối đa 40 dòng đầu:", "", "| t | đoạn | offset ms | NCC | PSR |", "|---|---|---|---|---|"]
    for p in bad_sync[:40]:
        L.append(f"| {fmt_t(p['t'])} | {p['id']} | {p['offset_ms']:+.0f} | {p['ncc']} | {p['psr']} |")
    unsure = [p for p in sync if not p["ok"]]
    L += ["", f"Không đủ tin cậy: {len(unsure)} đoạn (thường do nhạc/SFX/ồn che thoại, hoặc đoạn gần như lặng)."]

    L += ["", "## 2. Chuyển cảnh", "", f"{len(rows)} ranh giới; {len(flagged)} bị cờ. Cắt hình dò được ở "
          f"{sum(1 for r in rows if r['video_off_ms'] is not None)} ranh giới.", ""]
    if flagged:
        L += ["| t | # | trước | sau | cờ |", "|---|---|---|---|---|"]
        for r in flagged:
            L.append(f"| {fmt_t(r['t'])} | {r['i']} | {r['before']} | {r['after']} | {'; '.join(r['flags'])} |")
    L += ["", f"Hình đứng > {FREEZE_MIN_S}s ({len(frozen)} chỗ, {len(fz)} không có chủ ý):", ""]
    for f in frozen:
        L.append(f"- {fmt_t(f['t0'])}..{fmt_t(f['t1'])} ({f['dur']}s) {'(freeze/ảnh có chủ ý)' if f['intended'] else '**KHÔNG CHỦ Ý**'}")
    L += ["", f"Khung đen toàn video (luma < {BLACK_Y:.0f}): {len(black_runs)} đoạn" + (": " + ", ".join(f"{fmt_t(a)}-{fmt_t(b)}" for a, b in black_runs[:20]) if black_runs else "")]
    L += ["", "Contact sheet: " + (", ".join(Path(s).name for s in sheets_tr) or "(không có)")]

    L += ["", "## 3. Overlay", ""]
    if ov_rows:
        L += [f"{len(ov_rows)} overlay; {len(ovb)} bị cờ.", ""]
        if ovb:
            L += ["| at | id | dur | cờ |", "|---|---|---|---|"]
            for o in ovb:
                L.append(f"| {fmt_t(o['at'])} | {o['id']} | {o['duration']} | {'; '.join(o['flags'])} |")
        L += ["", "Contact sheet (đầu | giữa | cuối overlay): " + (", ".join(Path(s).name for s in sheets_ov) or "(không có)")]
    else:
        L += ["(bỏ qua)"]
    (out / "report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (out / "qa.json").write_text(json.dumps({"basic": basic, "ebur128": ebur, "verdict": verdict, "sync": sync, "trend": tr,
                                             "video_trend": vtr, "skew": skew, "transitions": rows, "frozen": frozen,
                                             "overlays": ov_rows, "runtime_s": round(runtime, 1)}, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
    log("\n".join(["", "=== KẾT LUẬN ==="] + verdict))
    log(f"\nBáo cáo: {out / 'report.md'}  ({runtime / 60:.1f} phút)")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        sys.exit(f"Lỗi: {e}")
