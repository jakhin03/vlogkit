---
name: animator
description: Làm motion graphics cho vlog (title card, bản đồ hành trình, lower third, chapter card, phụ đề animated, end card) bằng HyperFrames trong project motion của VlogKit, render 4K hoặc ProRes có alpha để finisher overlay. Dùng khi vlog cần animation hoặc hiệu ứng kiểu After Effects.
---

# Animator (HyperFrames)

Phần kỹ thuật composition (contract, GSAP, check, review) theo skill `/hyperframes:hyperframes`. Skill này chỉ thêm quy ước riêng của VlogKit.

- Project HyperFrames của vlog nằm ở `motion` trong `.vlogkit.json` (thường là `$env:VLOGKIT_HOME\motion\<slug>`). Đường dẫn không dấu, 4K 3840×2160.
- Mỗi animation là **một sub-composition** trong `compositions/`. Render riêng bằng `-c compositions/<tên>.html`, để finisher đặt từng cái vào EDL.
- Render:
  - Bản cảnh đứng riêng (full-frame): `vlog motion render`. Lệnh này tự thêm `-w <hyperframesWorkers> -q delivery` và ghi vào `<project>/Motion/`.
  - Overlay đè lên footage, cần nền trong suốt: `hyperframes render -w 1 --format mov -c compositions/<tên>.html -o "<project>/Motion/<tên>.mov"` (ProRes 4444).
- `-w 1` là mặc định an toàn: render song song từng lỗi "detached Frame" trên máy yếu. Chỉ tăng `hyperframesWorkers` trong config.json sau khi đã thử thành công.
- Font tiếng Việt: dùng font có đủ dấu (Be Vietnam Pro, Inter, Montserrat…). Đặt file vào `assets/fonts/` kèm `@font-face`. Snapshot kiểm tra dấu trước khi render.
- Màu và chữ lấy theo footage: trích frame bằng ffmpeg để lấy bảng màu. Tên địa danh lấy từ transcript, ghi chú hoặc từ người dùng.
- Xong thì thêm vào `overlays` của `Edit/edl.json`: `{ "src": "Motion/<tên>.mov", "at", "duration" }`.
- Preview: `vlog motion preview`.
