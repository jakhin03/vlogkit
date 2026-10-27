"""Export: Edit/edl.json -> "gói dự án" cho DaVinci Resolve / Final Cut / Premiere (FCPXML 1.9).

Dùng (qua CLI, chạy trong thư mục project):
    vlog export                       # -> Export/nle/<slug>.fcpxml + subs.srt + components.json + README.txt
    vlog export --edl X.json --out DIR [--name TÊN] [--fps 30000/1001]

Ánh xạ EDL -> FCPXML (media trỏ đường dẫn tuyệt đối tới footage gốc, không copy):
  video  -> spine (V1). speed -> timeMap; freeze -> timeMap giữ frame cuối; punch_in/x/y -> adjust-transform
            (scale + position); xfade -> <transition> Cross Dissolve (căn giữa điểm cắt); ảnh tĩnh -> <video>
            (+ Ken Burns bằng keyframe scale). audio_gain_db -> adjust-volume. Tiếng gốc đi kèm clip.
  covers -> lane 1.. (V2), tắt tiếng nếu audio_gain_db <= -60.
  overlays (ProRes alpha) -> lane tiếp theo (V3+), tự chia lane khi chồng nhau.
  audio  -> lane âm (A2+): dialog / music / sfx, fade_in/out, gain_db.
  KHÔNG mang được: grade ffmpeg (chỉ ghi vào <note>), stabilize, audio_lead/tail (J/L-cut), ducking nhạc,
  kiểu xfade khác fade (đều thành Cross Dissolve), nền mờ của ảnh dọc. Những chỗ này ghi marker/note.

Cấu trúc: spine chứa V1 + transition; mọi thứ khác là connected clip gắn vào đoạn V1 chứa điểm `at`.
CHƯA import thử vào Resolve/Final Cut (xem Edit/_v4/export_research.md).
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from urllib.parse import quote

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif"}
COVER_AUDIO_OFF = -60
DISSOLVE_UID = "FxPlug:4731E73A-8DAC-4113-9A30-AE85B1761265"
ROLE = {"music": "music", "sfx": "effects", "dialog": "dialogue"}


def F(x, lim=100000):
    return Fraction(x).limit_denominator(lim)


def rt(fr):
    fr = Fraction(fr)
    return f"{fr.numerator}s" if fr.denominator == 1 else f"{fr.numerator}/{fr.denominator}s"


def parse_rate(s):
    if not s or s == "0/0":
        return None
    n, _, d = str(s).partition("/")
    return Fraction(int(n), int(d or 1))


STD_FPS = [Fraction(24000, 1001), Fraction(24), Fraction(25), Fraction(30000, 1001), Fraction(30), Fraction(50),
           Fraction(60000, 1001), Fraction(60)]


def snap_fps(f):
    """Làm tròn fps đo được (vd 29.97 VFR) về fps chuẩn gần nhất nếu lệch < 1%."""
    best = min(STD_FPS, key=lambda x: abs(x - f))
    return best if abs(best - f) / best < 0.01 else f


def find_project():
    d = Path.cwd().resolve()
    for p in [d, *d.parents]:
        if (p / ".vlogkit.json").exists():
            return p
    return d


class Probe:
    def __init__(self):
        self.cache = {}

    def get(self, path):
        key = str(path)
        if key in self.cache:
            return self.cache[key]
        info = {"exists": Path(path).exists(), "dur": None, "fps": None, "w": None, "h": None,
                "audio": False, "video": False, "ch": 2, "rate": 48000,
                "image": Path(path).suffix.lower() in IMAGE_EXT}
        if info["exists"] and not info["image"]:
            try:
                out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
                                     capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
                j = json.loads(out)
                for s in j.get("streams", []):
                    if s["codec_type"] == "video" and not info["video"] and not s.get("disposition", {}).get("attached_pic"):
                        info.update(video=True, w=s.get("width"), h=s.get("height"),
                                    fps=snap_fps(parse_rate(s.get("avg_frame_rate")) or parse_rate(s.get("r_frame_rate"))))
                    elif s["codec_type"] == "audio" and not info["audio"]:
                        info.update(audio=True, ch=int(s.get("channels", 2)), rate=int(s.get("sample_rate", 48000)))
                if j.get("format", {}).get("duration"):
                    info["dur"] = F(j["format"]["duration"], 1000)
                    if info["fps"]:  # làm tròn xuống số nguyên frame nguồn
                        info["dur"] = Fraction(int(info["dur"] * info["fps"]), 1) / info["fps"]
            except Exception as e:  # noqa
                print(f"  cảnh báo: ffprobe lỗi {path}: {e}", file=sys.stderr)
        elif info["exists"]:
            info.update(video=True, w=4032, h=3024)
            try:
                from PIL import Image
                try:
                    import pillow_heif
                    pillow_heif.register_heif_opener()
                except Exception:
                    pass
                with Image.open(path) as im:
                    info["w"], info["h"] = im.size
            except Exception:
                pass
        self.cache[key] = info
        return info


class Exporter:
    def __init__(self, proj, edl, fps):
        self.proj, self.edl, self.fps = proj, edl, fps
        tl = edl.get("timeline", {})
        self.W, self.H = int(tl.get("width", 3840)), int(tl.get("height", 2160))
        self.fd = 1 / fps
        self.probe = Probe()
        self.assets, self.formats, self.warn = {}, {}, []
        self.res = ET.Element("resources")
        self.fmt_main = self.format(self.W, self.H, self.fd)
        ET.SubElement(self.res, "effect", id="rDissolve", name="Cross Dissolve", uid=DISSOLVE_UID)

    def abspath(self, src):
        p = Path(src)
        return p if p.is_absolute() else self.proj / p

    def fr(self, sec):
        return int(round(F(sec) * self.fps))

    def t(self, frames):
        return rt(frames * self.fd)

    def format(self, w, h, fd):
        key = (w, h, fd)
        if key not in self.formats:
            fid = f"r{len(self.formats) + 1}"
            self.formats[key] = fid
            attrs = {"id": fid, "name": f"FFVideoFormat{h}p", "width": str(w), "height": str(h)}
            if fd:
                attrs["frameDuration"] = rt(fd)
            ET.SubElement(self.res, "format", **attrs)
        return self.formats[key]

    def vformat(self, info, still=False):
        fd = None if still else (1 / info["fps"] if info["fps"] else self.fd)
        return self.format(info["w"] or self.W, info["h"] or self.H, fd)

    def asset(self, src):
        path = self.abspath(src)
        key = str(path)
        info = self.probe.get(path)
        if key in self.assets:
            return self.assets[key], info
        aid = f"a{len(self.assets) + 1}"
        self.assets[key] = aid
        if not info["exists"]:
            self.warn.append(f"không thấy file: {path}")
        a = ET.SubElement(self.res, "asset", id=aid, name=path.name, start="0s",
                          hasVideo="1" if info["video"] else "0", hasAudio="1" if info["audio"] else "0",
                          duration="0s" if info["image"] else rt(info["dur"] or Fraction(3600)))
        if info["video"]:
            a.set("format", self.vformat(info, info["image"]))
        if info["audio"]:
            a.set("audioSources", "1")
            a.set("audioChannels", str(info["ch"]))
            a.set("audioRate", str(info["rate"]))
        uri = path.resolve().as_uri() if path.exists() else "file:///" + quote(str(path).replace("\\", "/"), safe="/:")
        ET.SubElement(a, "media-rep", kind="original-media", src=uri)
        return aid, info

    @staticmethod
    def vol(el, db, fade_in=0, fade_out=0):
        if not db and not fade_in and not fade_out:
            return
        av = ET.SubElement(el, "adjust-volume", amount=f"{db:g}dB")
        if fade_in or fade_out:
            p = ET.SubElement(av, "param", name="amount")
            if fade_in:
                ET.SubElement(p, "fadeIn", type="easeIn", duration=rt(F(fade_in, 1000)))
            if fade_out:
                ET.SubElement(p, "fadeOut", type="easeOut", duration=rt(F(fade_out, 1000)))

    def transform(self, el, seg, dur_f):
        """punch_in/x/y và Ken Burns -> adjust-transform. position theo đơn vị FCPXML (chiều cao khung = 100)."""
        p = float(seg.get("punch_in", 1.0) or 1.0)
        kb = seg.get("kenburns")
        if p <= 1.0 and not kb:
            return
        tr = ET.SubElement(el, "adjust-transform")
        if p > 1.0:
            px, py = float(seg.get("punch_x", 0.5)), float(seg.get("punch_y", 0.5))
            cx = px * (1 - 1 / p) + 1 / (2 * p)
            cy = py * (1 - 1 / p) + 1 / (2 * p)
            ar = self.W / self.H
            tr.set("scale", f"{p:.4f} {p:.4f}")
            tr.set("position", f"{-(cx - 0.5) * p * 100 * ar:.3f} {(cy - 0.5) * p * 100:.3f}")
        if kb:
            k = float(kb)
            ka = ET.SubElement(ET.SubElement(tr, "param", name="scale"), "keyframeAnimation")
            ET.SubElement(ka, "keyframe", time="0s", value=f"{p:.4f} {p:.4f}")
            ET.SubElement(ka, "keyframe", time=self.t(dur_f), value=f"{p * k:.4f} {p * k:.4f}")

    def make_clip(self, seg, offset_f, dur_f, lane=None, role="dialog"):
        aid, info = self.asset(seg["src"])
        speed = F(seg.get("speed", 1.0) or 1.0, 1000)
        freeze = F(seg.get("freeze", 0) or 0, 1000)
        cin = F(seg.get("in", 0))
        extras = []
        if info["image"]:
            el = ET.Element("video", ref=aid, name=seg.get("id", "still"), start="0s")
        else:
            el = ET.Element("asset-clip", ref=aid, name=seg.get("id") or Path(seg["src"]).stem)
            if info["video"]:
                el.set("format", self.vformat(info))
            el.set("tcFormat", "NDF")
            el.set("audioRole", ROLE.get(role, "dialogue"))
        el.set("offset", self.t(offset_f))
        el.set("duration", self.t(dur_f))
        if lane:
            el.set("lane", str(lane))
        txt = [seg.get("id", ""), seg.get("note", "")]
        if seg.get("grade"):
            txt.append("grade ffmpeg (không mang theo): " + seg["grade"])
        txt = " | ".join(x for x in txt if x)
        if txt:
            ET.SubElement(el, "note").text = txt
        if not info["image"]:
            if speed != 1 or freeze:
                base = F(seg["out"]) - cin
                base_t = base / speed
                tm = ET.SubElement(el, "timeMap")
                ET.SubElement(tm, "timept", time="0s", value=rt(cin), interp="linear")
                ET.SubElement(tm, "timept", time=rt(base_t), value=rt(cin + base), interp="linear")
                if freeze:
                    ET.SubElement(tm, "timept", time=rt(base_t + freeze), value=rt(cin + base), interp="linear")
                el.set("start", "0s")
                extras.append(f"speed x{float(speed):g}" + (f", freeze {float(freeze):g}s" if freeze else ""))
            else:
                el.set("start", rt(cin))
        if info["video"]:
            self.transform(el, seg, dur_f)
        return el, info, extras


def alloc(lanes, start, end):
    """Lane đầu tiên (1,2,...) không chồng thời gian."""
    n = 1
    while True:
        used = lanes.setdefault(n, [])
        if all(end <= a or start >= b for a, b in used):
            used.append((start, end))
            return n
        n += 1


def build(proj, edl, fps, name):
    ex = Exporter(proj, edl, fps)
    segs = edl["video"]
    acc, bounds = Fraction(0), [0]
    for s in segs:
        acc += (F(s["out"]) - F(s["in"])) / F(s.get("speed", 1.0) or 1.0, 1000) + F(s.get("freeze", 0) or 0, 1000)
        bounds.append(ex.fr(acc))
    total_f = bounds[-1]

    root = ET.Element("fcpxml", version="1.9")
    root.append(ex.res)
    ev = ET.SubElement(ET.SubElement(root, "library"), "event", name=name)
    pr = ET.SubElement(ev, "project", name=name)
    seq = ET.SubElement(pr, "sequence", format=ex.fmt_main, duration=ex.t(total_f), tcStart="0s", tcFormat="NDF",
                        audioLayout="stereo", audioRate="48k")
    spine = ET.SubElement(seq, "spine")

    seg_els = []
    for i, s in enumerate(segs):
        off, end = bounds[i], bounds[i + 1]
        el, info, extras = ex.make_clip(s, off, end - off)
        if "audio_gain_db" in s and not info["image"]:
            Exporter.vol(el, float(s["audio_gain_db"]))
        mk = list(extras)
        if s.get("stabilize"):
            mk.append(f"stabilize {s['stabilize']} (chưa mang)")
        if s.get("audio_lead"):
            mk.append(f"J-cut audio_lead {s['audio_lead']}s (chưa mang)")
        if s.get("audio_tail"):
            mk.append(f"L-cut audio_tail {s['audio_tail']}s (chưa mang)")
        if mk:
            ET.SubElement(el, "marker", start=el.get("start", "0s"), duration=rt(ex.fd), value="; ".join(mk))
        x = float(s.get("xfade", 0) or 0)
        if i > 0 and x > 0:
            xf = max(2, ex.fr(min(x, 0.9 * (end - off) / float(fps))))
            xf -= xf % 2
            tr = ET.SubElement(spine, "transition", name="Cross Dissolve", offset=ex.t(off - xf // 2), duration=ex.t(xf))
            ET.SubElement(tr, "filter-video", ref="rDissolve", name="Cross Dissolve")
            if s.get("xfade_type", "fade") != "fade":
                ex.warn.append(f"{s['id']}: xfade_type={s['xfade_type']} -> Cross Dissolve")
        spine.append(el)
        seg_els.append((el, off, end))

    def attach(child, at_f):
        parent = seg_els[-1]
        for t in seg_els:
            if t[1] <= at_f < t[2]:
                parent = t
                break
        el, off, _ = parent
        st = F(0) if el.get("start") is None else Fraction(*[int(v) for v in (el.get("start")[:-1].split("/") + ["1"])[:2]])
        child.set("offset", rt(st + (at_f - off) * ex.fd))
        idx = len(el)
        for k, c in enumerate(el):
            if c.tag in ("marker", "chapter-marker", "rating", "keyword", "filter-video", "filter-audio"):
                idx = k
                break
        el.insert(idx, child)

    # covers -> lane 1..
    vl = {}
    for c in edl.get("covers", []):
        at = ex.fr(c["at"])
        d_s = (F(c["out"]) - F(c["in"])) / F(c.get("speed", 1.0) or 1.0, 1000)
        dur = max(1, ex.fr(F(c["at"]) + d_s) - at)
        lane = alloc(vl, at, at + dur)
        el, info, _ = ex.make_clip(c, at, dur, lane=lane)
        g = c.get("audio_gain_db", -90)
        Exporter.vol(el, -96 if g <= COVER_AUDIO_OFF else float(g))
        attach(el, at)
    nv_cover = len(vl)

    # overlays -> lane sau covers
    ol, comps = {}, []
    for o in edl.get("overlays", []):
        at = ex.fr(o["at"])
        aid, info = ex.asset(o["src"])
        dur = max(1, ex.fr(F(o["at"]) + F(o["duration"], 1000)) - at)
        lane = nv_cover + alloc(ol, at, at + dur)
        el = ET.Element("asset-clip", ref=aid, name=o.get("id", Path(o["src"]).stem), lane=str(lane),
                        duration=ex.t(dur), start="0s")
        if info["video"]:
            el.set("format", ex.vformat(info))
        ET.SubElement(el, "note").text = f"Overlay HyperFrames (ProRes 4444 alpha): {o['src']}"
        attach(el, at)
        comps.append({"id": o.get("id"), "file": o["src"], "at": o["at"], "duration": o["duration"]})

    # audio -> lane âm: dialog, music, sfx
    pending = []
    for a in edl.get("audio", []):
        info = ex.probe.get(ex.abspath(a["src"]))
        ain = F(a.get("in", 0))
        d_s = F(a["duration"], 1000) if a.get("duration") else max(Fraction(1, 10), (info["dur"] or Fraction(2)) - ain)
        at = ex.fr(a["at"])
        pending.append((a["kind"], a, at, max(1, ex.fr(F(a["at"]) + d_s) - at)))
    al = {"dialog": {}, "music": {}, "sfx": {}}
    for k, a, at, dur in pending:
        alloc(al[k], at, at + dur)
    counts = {k: len(v) for k, v in al.items()}
    base = {"dialog": 0, "music": counts["dialog"], "sfx": counts["dialog"] + counts["music"]}
    al = {"dialog": {}, "music": {}, "sfx": {}}
    for k, a, at, dur in sorted(pending, key=lambda p: p[2]):
        lane = -(base[k] + alloc(al[k], at, at + dur))
        aid, info = ex.asset(a["src"])
        el = ET.Element("asset-clip", ref=aid, name=a.get("id", k), lane=str(lane), duration=ex.t(dur),
                        start=rt(F(a.get("in", 0))), audioRole=ROLE.get(k, "dialogue"))
        n_txt = [a.get("id", ""), k, a.get("note", "")]
        if a.get("duck_under_dialog"):
            n_txt.append("duck_under_dialog: hạ nhạc khi có thoại (Fairlight/keyframe tay)")
        ET.SubElement(el, "note").text = " | ".join(x for x in n_txt if x)
        Exporter.vol(el, float(a.get("gain_db", 0)), float(a.get("fade_in", 0) or 0), float(a.get("fade_out", 0) or 0))
        attach(el, at)
    return root, total_f, comps, ex, {"v": nv_cover + len(ol), "a": sum(counts.values()), "ac": counts}


def main():
    ap = argparse.ArgumentParser(description="Xuất EDL -> FCPXML 1.9 cho DaVinci Resolve/FCP/Premiere")
    ap.add_argument("--edl")
    ap.add_argument("--out", help="thư mục gói dự án (mặc định Export/nle)")
    ap.add_argument("--name")
    ap.add_argument("--fps", help="vd 30000/1001 (mặc định lấy từ EDL)")
    args = ap.parse_args()
    proj = find_project()
    edl = json.loads((Path(args.edl) if args.edl else proj / "Edit" / "edl.json").read_text(encoding="utf-8"))
    fps = parse_rate(args.fps or edl.get("timeline", {}).get("fps", "30000/1001"))
    meta = {}
    if (proj / ".vlogkit.json").exists():
        meta = json.loads((proj / ".vlogkit.json").read_text(encoding="utf-8-sig"))
    name = args.name or meta.get("slug") or proj.name
    out = Path(args.out) if args.out else proj / "Export" / "nle"
    out.mkdir(parents=True, exist_ok=True)

    root, total_f, comps, ex, lanes = build(proj, edl, fps, name)
    ET.indent(root, space="  ")
    f = out / f"{name}.fcpxml"
    f.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n' + ET.tostring(root, encoding="unicode") + "\n",
                 encoding="utf-8")

    srt = proj / "Edit" / "subs.srt"
    if srt.exists():
        shutil.copy2(srt, out / "subs.srt")
    jobs = {}
    jp = proj / "Edit" / "motion_jobs.json"
    if jp.exists():
        try:
            for j in json.loads(jp.read_text(encoding="utf-8")):
                jobs[("Motion/" + j["out"]).replace("\\", "/")] = j
        except Exception as e:
            print(f"cảnh báo: không đọc được motion_jobs.json: {e}", file=sys.stderr)
    for c in comps:
        j = jobs.get(c["file"].replace("\\", "/"))
        if j:
            c["comp"], c["vars"] = j.get("comp"), j.get("vars")
    (out / "components.json").write_text(json.dumps(comps, ensure_ascii=False, indent=1), encoding="utf-8")

    secs = total_f * float(ex.fd)
    (out / "README.txt").write_text(
        f"Gói dự án NLE: {name}\n"
        f"Timeline {ex.W}x{ex.H} @ {float(fps):.3f} fps, {secs / 60:.1f} phút; {len(edl['video'])} đoạn V1, "
        f"{len(edl.get('covers', []))} cover, {len(edl.get('overlays', []))} overlay, {len(edl.get('audio', []))} audio.\n\n"
        "DaVinci Resolve: File > Import > Timeline > Import AAF, EDL, XML... > chọn .fcpxml.\n"
        "Phụ đề: File > Import > Subtitle... > subs.srt.\n"
        "Không mang theo: grade ffmpeg (nằm trong note từng clip), stabilize, J/L-cut, ducking nhạc. Xem marker/note.\n"
        "components.json: overlay + biến để sửa chữ rồi render lại bằng `vlog motion batch`.\n"
        "Nếu đổi vị trí project/footage, chạy lại `vlog export`.\n", encoding="utf-8")

    print(f"Đã xuất: {f}")
    print(f"  {total_f} frame ({secs:.1f}s), {len(ex.assets)} asset, lane video phụ: {lanes['v']}, lane audio: {lanes['a']} {lanes['ac']}")
    for w in ex.warn[:15]:
        print("  cảnh báo:", w)
    if len(ex.warn) > 15:
        print(f"  ... và {len(ex.warn) - 15} cảnh báo khác")


if __name__ == "__main__":
    main()
