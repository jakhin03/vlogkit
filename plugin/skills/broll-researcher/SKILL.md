---
name: broll-researcher
description: Tìm B-roll, ảnh, bản đồ, thông tin địa danh cho vlog bằng Claude in Chrome, ghi lại nguồn và license vào Edit/broll.md (VlogKit). Dùng khi vlog thiếu cảnh, cần tư liệu, ảnh flycam hoặc dữ kiện để lồng tiếng hay làm chữ.
---

# B-roll researcher (Claude in Chrome)

Dùng skill `claude-in-chrome` để thao tác trình duyệt: mở tab mới, không đụng vào tab người dùng đang mở.

## Quy trình
1. Đọc `Edit/story.md` và `Edit/edl.json` để biết chỗ nào thiếu cảnh, và cần cảnh gì (địa điểm, thời điểm trong ngày, góc máy).
2. Tìm theo thứ tự ưu tiên license:
   - Pexels, Pixabay, Unsplash: miễn phí, dùng thương mại được.
   - Wikimedia Commons: kiểm tra license từng file, CC BY cần ghi nguồn.
   - Nguồn có bản quyền: chỉ ghi link tham khảo, **không tải về**.
3. Ghi vào `Edit/broll.md` theo bảng: cảnh cần | link | tác giả | license | ghi nguồn bắt buộc? | đã tải (đường dẫn).
4. Chỉ tải về `Edit/broll/` những file có license cho phép, và chỉ khi người dùng đồng ý tải.
5. Dữ kiện dùng làm chữ hoặc lồng tiếng (độ cao, năm, tên gọi) phải ghi kèm nguồn. Hai nguồn trở lên mâu thuẫn nhau thì báo cho người dùng.

Không đăng nhập, không điền form, không mua gì khi người dùng chưa xác nhận.
