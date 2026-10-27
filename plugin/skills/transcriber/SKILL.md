---
name: transcriber
description: Nghe footage và chuyển lời nói tiếng Việt thành text có timestamp từng từ, chạy local (PhoWhisper-large qua faster-whisper; Parakeet làm bản nhanh). Dùng khi cần transcript, tìm đoạn ai nói gì, chọn soundbite hoặc làm phụ đề.
---

# Transcriber (local)

## Hai engine
| | `vlog transcribe2` (**chính**) | `vlog transcribe` (nhanh) |
|---|---|---|
| Model | PhoWhisper-large (VinAI), CTranslate2 int8 | Parakeet CTC 0.6B VI + KenLM 4-gram |
| Chất lượng trên vlog ồn | Tốt: câu liền mạch, đúng tên riêng nhờ glossary | Thô: dính chữ, mất từ |
| Tốc độ CPU | Khoảng 1–2× realtime (140 phút audio mất 1.5–2 giờ) | Khoảng 3× realtime |
| Output | `Transcripts/whisper/` | `Transcripts/` |
| Hạn chế | Viết thường, không dấu câu. Phụ đề tự viết hoa đầu câu và tên riêng theo glossary | Đưa vào đoạn dài là hỏng, nên cắt 20–30 s |

So sánh thực tế trên 4 clip thoại (10/2026), câu review quán mì:
- PhoWhisper: *"…phục vụ quá tệ… đợi quá lâu, 30 phút nó mới bưng mì ra"*
- Parakeet: *"Mình cai ở miền cây sơ quân của Bình"*

EraX-WoW-Turbo (`--model erax`) nhanh hơn nhưng hay bịa câu ở đầu clip, nên không dùng làm mặc định.

```
vlog transcribe2 Videos                         # cả thư mục, bỏ qua clip đã có
vlog transcribe2 Videos --clips 0023,0029       # chỉ các clip có tên chứa chuỗi
vlog transcribe2 Videos --force --no-denoise    # làm lại, tắt lọc ồn
```
- **Glossary** `Edit/glossary.txt`: tên người, địa danh, mỗi dòng một mục. Được đưa vào initial_prompt của Whisper **và** dùng để viết hoa trong phụ đề. Bổ sung tên thật ngay từ đầu project.
- Mỗi segment có `avg_logprob`, `no_speech_prob`. Mỗi từ có `prob`. Từ có `prob` < 0.4 thì cần nghi ngờ.
- VAD (Silero) đã bật. Clip B-roll không thoại đôi khi vẫn ra 1–2 câu bịa, nên đặt `"subs": false` hoặc dựa vào quy tắc `audio_gain_db <= -6`.
- Khi cần chính xác tuyệt đối (phụ đề): `vlog subs`, rồi người dùng sửa `Edit/subs.srt` trong **Subtitle Edit** (đã cài), sau đó `vlog render --subs`.

## Đọc kết quả để dựng
- Đọc `Transcripts/whisper/_ALL_TRANSCRIPTS.md` trước. Bản Parakeet chỉ dùng khi clip chưa có bản Whisper.
- Cắt đúng câu nói: lấy `start` của từ đầu, `end` của từ cuối trong `words`, rồi nới khoảng 0.15 s mỗi đầu. Kiểm tra bằng `vlog review` (báo các chỗ cắt ngang giữa một từ).
