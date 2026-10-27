---
name: designer
description: Hệ thống thiết kế hình ảnh cho vlog VlogKit: font, màu, kiểu phụ đề, title card, lower third, chú thích meme, chapter card, end card, chỉnh màu footage. Dùng trước khi làm bất kỳ chữ hay đồ hoạ nào trên video, để mọi thành phần đồng bộ một phong cách.
---

# Designer (VlogKit)

Mỗi project chọn **một phong cách** và ghi vào `Edit/style.md`, rồi animator, finisher và comedy-editor cùng theo. Phần kỹ thuật HyperFrames xem `/hyperframes:hyperframes`. Trước khi tự vẽ một hiệu ứng, tìm block có sẵn trong registry (`/hyperframes:hyperframes-registry`, khoảng 450 block: caption, lower third, kinetic type, transition, map…).

## Font (đều hỗ trợ đủ dấu tiếng Việt)
- **Be Vietnam Pro**: có sẵn trong `$env:VLOGKIT_HOME\fonts\` (Bold/ExtraBold/Black/SemiBold, OFL). Dùng cho phụ đề, chú thích, lower third. Trong HyperFrames: copy file vào `assets/fonts/` + `@font-face`.
- **Playfair Display**: có sẵn trong HyperFrames. Dùng cho title kiểu điện ảnh, hoài niệm.
- **Montserrat / Inter / Poppins**: có sẵn trong HyperFrames. Dùng cho chữ phụ, ngày tháng, số.
- Luôn snapshot kiểm tra dấu (ằ, ữ, ỗ, ậ, đ) trước khi render.

## Màu
- Lấy bảng màu từ chính footage: trích 3–5 frame tiêu biểu bằng ffmpeg, chọn 1 màu nhấn (accent) và 1 màu chữ.
- Vlog hài, vui: accent tươi (vàng `#FFD23F`, cam `#FF7A1A`), chữ trắng viền đen dày.
- Vlog điện ảnh: chữ kem `#FFF8EF`, accent theo tông hoàng hôn, có vầng tối mềm phía sau chữ.

## Các thành phần (render ProRes 4444 alpha → `Motion/`, finisher đặt vào `overlays`)
| Thành phần | Quy cách |
|---|---|
| Phụ đề thoại | `vlog subs` + `vlog render --subs`: Be Vietnam Pro Bold, trắng viền đen, đáy khung. Tối đa 40 ký tự/dòng, 1 dòng |
| Chú thích meme | Be Vietnam Pro Black 110–140 px, nghiêng −3°, nền khối màu accent, pop-in 0.15 s (scale 0.6→1.05→1), đứng 1.2–2 s |
| Lower third / địa danh | "📍 Thủy điện Hòa Bình" góc dưới trái, trong vùng title-safe 80%, trượt vào 0.4 s |
| Chapter card | "NGÀY 2" + chữ phụ, 2–2.5 s, đặt trên B-roll đẹp, không dùng nền đen |
| Title | 3.5–4.5 s, đặt trên shot đẹp nhất có khoảng trống |
| End card | 15–20 s cuối, chừa chỗ cho end screen YouTube (2 video + nút subscribe) |

Nên dựng mỗi thành phần thành một sub-composition có biến (`data-composition-variables`), để render nhiều bản chỉ bằng `hyperframes render --variables '{"text":"..."}'` hoặc `--batch`.

## Chỉnh màu footage (`grade` trong EDL)
- Cả timeline: `"timeline": {"grade": "eq=contrast=1.05:saturation=1.12:gamma=0.98"}`. Từng đoạn có thể ghi đè `"grade"`.
- Pocket 3 (BT.709, không phải D-Log): chỉ cần tăng nhẹ saturation và contrast. iPhone 4K thường đã đẹp, nên đặt `"grade": ""` cho clip iPhone nếu bị quá màu.
- Cảnh hoàng hôn, đêm: `colorbalance=rs=.05:bs=-.05` (ấm) hoặc `curves=preset=increase_contrast`.
- So sánh trước và sau bằng cách trích frame cùng thời điểm.
