---
name: sound-designer
description: Tạo và đặt sound effect, ambience, nhạc nền cho vlog bằng VlogKit (AudioLDM2 hoặc Stable Audio chạy local), mix và ducking bằng ffmpeg. Dùng khi cần whoosh, foley, tiếng môi trường, chọn nhạc hoặc cân âm lượng.
---

# Sound designer (local)

```
vlog sfx "fast airy whoosh transition" --seconds 2 --n 3 --steps 50 --out "Audio/sfx"
vlog sfx "mountain stream with birds, morning ambience" --seconds 10 --out "Audio/sfx"
vlog sfx "..." --model stable-audio      # 44.1 kHz stereo, cần `hf auth login` + Agree trên trang model
```
- Prompt viết bằng tiếng Anh, cụ thể: nguồn âm, chất liệu, nhịp, không gian. Ví dụ "camera shutter click, close mic", "motorbike passing by on wet road".
- Mỗi lần tạo vài biến thể (`--n 3`) để chọn. Tốc độ trên CPU khoảng 100 s cho 2 biến thể × 3 s.
- **License:** AudioLDM2 (mặc định) chỉ dùng phi thương mại. Nếu vlog bật kiếm tiền: dùng `--model stable-audio` (miễn phí khi doanh thu dưới 1 triệu USD/năm) hoặc âm thanh CC0 (Freesound lọc CC0, Sonniss GDC bundle) lưu ở `$env:VLOGKIT_HOME\sfx-library`.
- Không tự tạo nhạc nền dài bằng các model này. Nhạc lấy từ nguồn có license (YouTube Audio Library, nhạc người dùng cung cấp), đặt trong `Audio/music`.

## Ghi vào EDL
Thêm vào `audio` của `Edit/edl.json`: `{ "kind": "sfx"|"ambience"|"music", "src", "at", "gain_db" }`.

## Mức tham chiếu khi mix
| Loại | Mức |
|---|---|
| Lời thoại | khoảng -16 LUFS |
| Nhạc nền dưới lời thoại | -18 đến -24 dB, ducking bằng `sidechaincompress=threshold=0.05:ratio=8:attack=20:release=400` |
| SFX | -6 đến -12 dB, tuỳ độ nổi |
| Bản xuất cuối | `loudnorm=I=-14:TP=-1:LRA=11` (YouTube) |

AudioLDM2 xuất 16 kHz mono: khi mix, resample lên 48 kHz bằng `aresample=48000`.
