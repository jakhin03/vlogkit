---
name: transcriber
description: Nghe footage và chuyển lời nói tiếng Việt thành text có timestamp bằng Parakeet CTC 0.6B Vietnamese chạy local (VlogKit). Dùng khi cần transcript, tìm đoạn ai đó nói gì, làm phụ đề hoặc chọn soundbite.
---

# Transcriber (Parakeet tiếng Việt, local)

```
vlog transcribe Videos                 # cả thư mục (đệ quy), bỏ qua clip đã có transcript
vlog transcribe "Videos/A/clip.mp4"    # một file
vlog transcribe Videos --force         # làm lại tất cả
vlog transcribe Videos --no-lm         # tắt language model (nhanh hơn, kém hơn)
```
Output nằm trong `Transcripts/`, cạnh thư mục được truyền vào:
- `<thư mục>__<clip>.json`: `segments[{start,end,text,raw?}]` và `words[{start,end,word}]`. Thời gian tính bằng giây, theo thời gian trong clip gốc.
- `<…>.srt`
- `_ALL_TRANSCRIPTS.md`: file tổng hợp. Đọc file này trước.

## Cách hoạt động (đừng thay đổi khi chưa đo lại)
- Audio được cắt thành đoạn 20–30 s tại chỗ im lặng. **Đưa vào đoạn dài sẽ hỏng kết quả**: thử 300 s chỉ ra 3 từ, cắt 30 s ra 124 từ trên cùng một đoạn audio.
- Timestamp từng từ lấy từ greedy CTC. Text của câu lấy từ beam search + KenLM 4-gram (alpha 0.3, beta 1.0).
- Khi LM sửa câu, bản greedy được giữ ở `raw`.
- Tốc độ trên CPU khoảng 3× realtime (140 phút audio mất khoảng 45 phút). Có GPU NVIDIA thì nhanh hơn nhiều.

## Đọc kết quả cho đúng
- Footage vlog thường ồn và nhiều người nói chen nhau, nên text còn thô. Dùng transcript để **tìm vị trí**, rồi so `text` với `raw` để đoán ý.
- Phụ đề phải được người dùng duyệt từng câu trước khi đưa vào video.
- Khi cắt đúng câu nói: lấy `start` của từ đầu, `end` của từ cuối trong `words`, rồi nới thêm khoảng 0.15 s mỗi đầu.
