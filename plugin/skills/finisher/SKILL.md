---
name: finisher
description: Cắt ghép, dựng rough cut và xuất bản cuối 4K cho vlog bằng ffmpeg theo Edit/edl.json (VlogKit). Dùng khi cần cắt clip, nối, chuyển cảnh, overlay animation, mix audio, làm proxy, xuất video hoặc kiểm tra file xuất.
---

# Finisher (ffmpeg)

Đọc encoder từ `CLAUDE.md` của project hoặc `$env:VLOGKIT_HOME\config.json` (`encoder`, `encoderArgs`). Encoder do `vlog doctor` chọn theo phần cứng, thứ tự ưu tiên: NVENC → QSV → AMF → libx265.

## Công cụ chính: `vlog render`
- `vlog render`: dựng proxy 1080p từ `Edit/edl.json` → `Edit/rough_cut.mp4`.
- `vlog render --final`: 4K bằng encoder trong config → `Export/<slug>_4K.mp4`.
- `vlog render --vertical`: bản Shorts 9:16, dùng `Edit/edl_shorts.json` nếu có. Mỗi mục có thể đặt `crop_x` (0–1) để chọn vị trí khung crop.
- Ảnh tĩnh (jpg/png/**heic**) đặt thẳng vào `video`: `{"src": "Videos/…/IMG_5100.HEIC", "in": 0, "out": 1.5, "kenburns": 1.06}`. Renderer tự chuyển HEIC sang PNG, đặt ảnh dọc giữa nền mờ. Mặc định ảnh **đứng yên** (`kenburns` 1.0); muốn zoom chậm đặt 1.03–1.06 (mượt, dựng ở 4x rồi thu nhỏ nên không rung). Ảnh panorama rộng > 2:1: `"pan": "lr"|"rl"` chạy cửa sổ 16:9 ngang qua ảnh (ease in-out, thời lượng = out − in), `"pan": "fit"` (mặc định) vừa chiều rộng trên nền mờ. Hợp với chuỗi ảnh nhanh 0.4–0.8 s/ảnh + tiếng chụp ảnh.
- Concat ghi `duration` = thời lượng EDL cho từng đoạn. Đừng bỏ: không có thì mỗi đoạn dài thêm 0–30 ms (làm tròn frame/AAC), sau 30 đoạn thoại lệch overlay/SFX/nhạc ~0.2 s, cuối video ~0.6 s. Kiểm tra lệch: cross-correlate envelope thoại của `joined.mp4` với nguồn tại vài đoạn đầu/giữa/cuối.
- Mỗi đoạn được cache trong `Edit/.cache/<profile>/`. Sửa EDL thì chỉ đoạn đổi được render lại, còn overlay và audio mix chạy lại ở pass cuối.
- Mẹo: viết EDL bằng một script nhỏ (`Edit/build_edl.py`), neo nhạc và overlay theo `id` đoạn để chúng tự dời khi sửa dựng.
- Hạn chế hiện tại: loudnorm chạy một lượt nên thường ra khoảng -16 LUFS thay vì -14.
- Trường nâng cao (chi tiết trong docstring `scripts/render_edl.py`):
  - `punch_x` / `punch_y` (0–1, mặc định 0.5, trên `video` và `covers`): tâm vùng crop của `punch_in` (0 = sát trái/trên, 1 = sát phải/dưới). Ví dụ `"punch_in": 1.5, "punch_x": 0.67, "punch_y": 0.6`.
  - `covers` (top-level): `{id, src, in, out, at, speed?, grade?, punch_in?, stabilize?, audio_gain_db? (mặc định -90 = câm), transition_in/out? ("fade" = hoà alpha 0.25 s)}`. Lớp: main < covers < overlays < subs.
  - `audio_lead` / `audio_tail` (giây) trên `video`: J/L-cut, lấy thêm audio từ file nguồn, crossfade 0.15 s, tiếng đoạn kia bị ép ~-18 dB trong khoảng chồng. Không đổi thời lượng hình.
  - `xfade` (0.2–1.0 s) + `xfade_type` (`fade` mặc định, `fadeblack`, `wipeleft`, `slideleft`, `smoothleft`, `circleopen`): hoà với đoạn trước trong s giây đầu, KHÔNG đổi tổng thời lượng (`at` tính như cắt thẳng). Nền hoà = footage chạy tiếp sau `out` của đoạn trước (cần đủ footage), thiếu thì giữ frame cuối.
  - `fill` (`"blur"`|`"pad"`) trên `video` và `covers`: nền cho nguồn không vừa khung 16:9. `blur` = chính khung hình phóng to, làm mờ, tối nhẹ (như ảnh dọc); `pad` = viền đen. Mặc định tự `blur` khi nguồn dọc (rộng/cao < 1, đã tính rotation), nguồn ngang giữ nguyên cache cũ. Bản dọc 9:16 và đoạn có `stabilize` luôn dùng pad.
  - `music_duck_db` (dB <= 0) trên `video`: ép nhạc nền (audio `duck_under_dialog`) xuống mức đó suốt đoạn (ramp 0.25 s ngoài hai đầu; -90 ≈ tắt). Dùng khi đoạn có nhạc/lời hát thật trong xe cần nghe, hoặc nhạc gốc đè lên nhạc nền. Muốn hạ tiếng gốc thì dùng `audio_gain_db`.
  - `stabilize` (0–1) trên `video` và `covers`: vidstab hai lượt (trf cache ở `Edit/.cache/stab/`), tự zoom không lộ viền; không có libvidstab thì fallback `deshake` kèm cảnh báo. Final 4K phải detect lại ở 4K nên chậm hơn proxy.

## Nguyên tắc
- Không ghi đè footage gốc. File trung gian để trong `Edit/`, bản cuối để trong `Export/`.
- Dựng nháp ở **proxy 1080p** cho nhanh (`scale=-2:1080`, `-c:v libx264 -crf 23 -preset veryfast`). Chỉ render 4K khi người dùng đã duyệt bản nháp.
- Cắt chính xác từng frame: re-encode, dùng `trim`/`atrim` + `setpts=PTS-STARTPTS` trong `filter_complex`. Tránh `-c copy` khi điểm cắt không trùng keyframe.
- Footage nhiều fps khác nhau (59.94, 30, 24) thì conform về fps của timeline bằng `fps=`, và scale + pad về 3840×2160 (`scale=3840:2160:force_original_aspect_ratio=decrease,pad=3840:2160:(ow-iw)/2:(oh-ih)/2`).
- Footage 10-bit: giữ `p010le` / `yuv420p10le` tới bản cuối.
- Với QSV: decode bằng `-hwaccel qsv -hwaccel_output_format qsv` chỉ khi không có filter CPU. Có filter thì decode bằng CPU, filter xong mới encode bằng `hevc_qsv`.

## Mẫu lệnh
- **Nối clip theo EDL.** Một `filter_complex` cho mỗi đoạn:
  `[0:v]trim=74.8:79.1,setpts=PTS-STARTPTS,fps=60000/1001,scale=...[v0]; [0:a]atrim=74.8:79.1,asetpts=PTS-STARTPTS[a0]; ... [v0][a0][v1][a1]concat=n=N:v=1:a=1[v][a]`
- **Overlay animation có alpha** (ProRes 4444 từ HyperFrames):
  `[base][ov]overlay=enable='between(t,AT,AT+DUR)':eof_action=pass`. Đặt `setpts=PTS-STARTPTS+AT/TB` cho overlay.
- **Ducking nhạc dưới lời thoại:**
  `[music][dialog]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=400[duck]; [dialog][duck]amix=inputs=2:normalize=0`
- **Xuất bản cuối:**
  `<encoderArgs> -pix_fmt p010le -c:a aac -b:a 320k -ar 48000 -af loudnorm=I=-14:TP=-1:LRA=11 -movflags +faststart`
- **Contact sheet để xem nhanh một clip:**
  `ffmpeg -i clip -vf "fps=1/5,scale=480:-1,tile=6x4" -frames:v 1 Edit/_sheets/clip.jpg`

## Kiểm tra trước khi giao
- `ffprobe` bản xuất: độ phân giải, fps, thời lượng có khớp EDL không.
- Đo loudness: `ffmpeg -i out.mp4 -af ebur128=peak=true -f null -`.
- Trích vài frame ở các điểm cắt và overlay rồi xem bằng mắt.
