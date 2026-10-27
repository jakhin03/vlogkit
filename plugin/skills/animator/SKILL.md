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
  - **Nhiều overlay cùng một mẫu** (chú thích meme, thẻ đếm, chapter, lower third): viết mỗi loại thành một file độc lập trong `compositions/`, khai báo biến bằng `data-composition-variables` trên `<html>` và đọc qua `window.__hyperframes.getVariables()`. Liệt kê các bản cần render trong `Edit/motion_jobs.json`, mỗi mục `{"comp": "meme", "out": "v2/m_wifi.mov", "vars": {"text": "…"}}`, rồi chạy `vlog motion batch` (thêm `--force` để render lại cả file đã có). Lệnh này render ProRes 4444 alpha 4K vào `<project>/Motion/<out>`. Nên thiết kế trong khung 1920×1080, lệnh tự thêm `--resolution landscape-4k`. Mỗi overlay 2–5 s mất khoảng 20–40 s render.
  - Đừng vừa gắn `data-var-text` vừa sửa chữ của cùng phần tử bằng script (ví dụ tách từng ký tự): chữ sẽ bị nhân đôi.
  - `index.html` có thể dùng làm gallery mount tất cả các mẫu để `hyperframes check` / `snapshot` kiểm tra cùng lúc.
- `-w 1` là mặc định an toàn: render song song từng lỗi "detached Frame" trên máy yếu. Chỉ tăng `hyperframesWorkers` trong config.json sau khi đã thử thành công.
- Font tiếng Việt: dùng font có đủ dấu (Be Vietnam Pro, Inter, Montserrat…). Đặt file vào `assets/fonts/` kèm `@font-face`. Snapshot kiểm tra dấu trước khi render.
- Màu và chữ lấy theo footage: trích frame bằng ffmpeg để lấy bảng màu. Tên địa danh lấy từ transcript, ghi chú hoặc từ người dùng.
- Xong thì thêm vào `overlays` của `Edit/edl.json`: `{ "src": "Motion/<tên>.mov", "at", "duration" }`.
- Preview: `vlog motion preview`.
