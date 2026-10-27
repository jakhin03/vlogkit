---
name: comedy-editor
description: Dựng vlog theo hướng vui, hài: nhịp cắt vào câu chốt, cảnh phản ứng, zoom punch-in, dừng hình kèm chữ, phụ đề nhấn mạnh, SFX hài, running gag. Dùng khi người dùng muốn vlog "hài hài", "buồn cười", "vui nhộn", hoặc khi một đoạn có câu đùa cần làm nổi bật.
---

# Comedy editor (VlogKit)

Dựng theo hướng hài là **dựng theo câu chốt**. Đọc transcript để tìm câu đùa trước, rồi mới chọn hình. Nguồn: các bài hướng dẫn dựng hài của Finchley (blog studio, nên coi là gợi ý) và kinh nghiệm dựng vlog. Kỹ thuật tổng quát xem thêm `vlogkit:director/references/vlog-craft.md`.

## Nguyên tắc nhịp
1. **Cắt ngay sau câu chốt.** Không để khoảng lặng dư sau punchline (`out` = cuối từ cuối + 0.1–0.3 s). Nếu có tiếng cười thì giữ lại đến hết tiếng cười.
2. **Giữ đủ phần dựng câu chuyện (setup).** Câu đùa cần ngữ cảnh. Không cắt vụn đoạn nói chuyện. Lấy trọn cả đoạn hỏi → đáp → cười, kể cả 20–40 s, rồi dùng B-roll hoặc jump cut để rút gọn phần thừa *bên trong* đoạn đó.
3. **Cảnh phản ứng thường buồn cười hơn câu đùa.** Sau câu chốt, cắt sang mặt người nghe 1–2 s. Tìm phản ứng trong cùng clip (người khác trong khung hình) hoặc clip quay cùng lúc.
4. **Jump cut** cho đoạn ậm ừ, lặp lại, im lặng ngượng. Cắt im lặng đi, hoặc *giữ* im lặng 1–1.5 s rồi chèn chữ "…" hoặc tiếng dế kêu.
5. **Running gag:** một câu hoặc một chi tiết lặp lại xuyên suốt video (ví dụ "yêu cầu giải trình", "phát biểu cảm nghĩ", "Khánh kiệm lời"). Lần thứ 2–3 cắt nhanh hơn, kèm chữ nhắc lại.
6. **Đối lập** (contrast cut): lời nói ngược với hình. Ví dụ "trời lạnh" cắt sang cảnh nắng chói; "đi bộ thôi" cắt sang cảnh đã ngồi lên xe điện.

## Công cụ trong EDL (`vlog render`)
| Hiệu ứng | Cách làm |
|---|---|
| Zoom nhấn mạnh (punch-in) | Tách đoạn tại câu chốt, đoạn sau đặt `"punch_in": 1.25` (zoom thẳng vào mặt) |
| Dừng hình + chữ | Đặt `"freeze": 1.2` ở đoạn cần dừng, overlay chữ (HyperFrames) trong khoảng freeze, SFX "record scratch" |
| Slow motion kịch tính | `"speed": 0.5` (Pocket 3 quay 60p nên vẫn mượt) + nhạc hoành tráng giả, cho cảnh vấp, trượt cỏ, nhảy |
| Tua nhanh | `"speed": 4`–`30` cho cảnh chờ đợi, dọn đồ, chơi game; kèm chữ "40 phút sau…" |
| Phụ đề nhấn | Phụ đề thường theo `vlog subs`. Câu chốt dùng overlay chữ to riêng (HyperFrames, xem skill `designer`) |
| Chú thích kiểu meme | Overlay chữ ngắn: "*anh Thành lùi xe lần thứ 3*", "📍 Hòa Bình, 29°C" |

## SFX hài
- AudioLDM2 (`vlog sfx`) làm tốt whoosh, gió, nước, tiếng đám đông. Làm **kém** các SFX meme như vine boom, record scratch, bonk, tiếng dế, ding.
- SFX meme: tải từ **Pixabay Sound Effects** (cùng license với nhạc Pixabay, miễn phí) bằng Claude in Chrome. Xin phép người dùng trước khi tải. Lưu vào `$env:VLOGKIT_HOME\sfx-library\comedy\` để dùng lại cho mọi project, ghi nguồn trong `LICENSES.md`.
- Mức âm lượng: SFX hài to hơn SFX thường (-4 đến -8 dB), đặt **trước** câu chốt 0–80 ms hoặc **đúng** khung dừng hình.
- Tiết chế: tối đa khoảng 1 SFX meme mỗi 30–45 s, nếu không sẽ thành ồn.

## Quy trình cho một đoạn hài
1. Tìm câu đùa trong `Transcripts/whisper/_ALL_TRANSCRIPTS.md` (hoặc bản Parakeet), xem contact sheet để biết ai đang trong khung hình.
2. Lấy trọn từ câu dựng (setup) tới hết tiếng cười, ghi vào EDL với `note` mô tả câu đùa.
3. Chọn 1 trong các kỹ thuật: punch-in, dừng hình + chữ, phản ứng, đối lập. Chỉ chọn một, đừng chồng nhiều.
4. Phụ đề cho cả đoạn (`vlog subs`). Người dùng sửa câu sai trong Subtitle Edit.
5. `vlog render` → `vlog review` → xem lại các vết cắt.
