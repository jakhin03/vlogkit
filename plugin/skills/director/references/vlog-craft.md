# Tay nghề dựng vlog YouTube — quy tắc thực hành cho VlogKit

Tổng hợp từ research (10/2026). Đa số nguồn là blog của các hãng công cụ, nên đây là **quy tắc kinh nghiệm, không phải số liệu đo**. Đo lại bằng biểu đồ Audience Retention của kênh mình rồi chỉnh.

## 1. Hook: 30 giây đầu
- Người xem quyết định ở lại hay không trong vài giây đầu. Nếu tụt mạnh trong 30 s đầu thì lỗi ở hook. Nếu tụt dần ở giữa video thì lỗi ở nhịp dựng. [outlierkit, vidIQ]
- Công thức 10/10/10 [outlierkit]:
  - 0–10 s: chứng minh lời hứa của tiêu đề, bằng cảnh đẹp nhất hoặc khoảnh khắc đỉnh nhất.
  - 10–20 s: vì sao người xem nên quan tâm.
  - 20–30 s: hé lộ những gì sắp có.
- **Cold open** [Casey Neistat qua Artlist/Fstoppers]: mở bằng một khoảnh khắc giữa chuyến (câu nói hài, cảnh wow), *rồi* mới cắt về đầu hành trình.
- Không mở bằng phần giới thiệu dài hay bối cảnh. Cho người xem thấy giá trị bằng hình trước, giải thích sau. [gyre]

## 2. Cấu trúc
- Khung của Casey Neistat: **cold open → hint (hé lộ) → setup → nội dung chính → wrap-up**. Bên trong mỗi chặng lặp lại một mini-arc nhỏ (đến nơi → trải nghiệm → cảm xúc hoặc câu chốt). Được phép đảo thứ tự thời gian nếu câu chuyện hay hơn. [Artlist, Fstoppers]
- Cứ khoảng 2–3 phút lại **mở vòng**: hé lộ thứ sắp tới ("lát nữa…", một cảnh flash-forward) để giữ chân ở phần giữa. [outlierkit]
- Câu chuyện thường được tìm ra lúc dựng, không phải lúc quay: đọc transcript và log trước, sau đó mới chốt arc. [Casey Neistat qua chaindesk]
- Cắt không thương tiếc: bỏ cảnh trùng lặp, đoạn chờ đợi, đoạn mà không ai nói gì đáng giá. [Splice]

## 3. Nhịp dựng
- Vlog du lịch nên có thay đổi hình ảnh **khoảng mỗi 3 s**: góc mới, chữ, zoom hoặc pan. Nhưng đừng cắt quá dồn dập liên tục. [Splice]
- Giữ hai chế độ nhịp xen kẽ:
  - **Montage**: cắt nhanh theo beat nhạc, 0.5–2 s một shot. Dùng cho di chuyển, chuẩn bị, ăn uống.
  - **Moment**: để cảnh "thở" 4–10 s. Dùng cho câu nói hay, phản ứng, cảnh đẹp toàn cảnh.
- Slow motion và timelapse dùng để đổi nhịp, không dùng tràn lan. Pocket 3 quay 59.94 fps nên chạy chậm 50% trên timeline 29.97 vẫn mượt.

## 4. Kiểu cắt
| Kiểu | Khi dùng | Thực hiện trong EDL / ffmpeg |
|---|---|---|
| **Jump cut** | Rút gọn một đoạn nói dài | Cắt bỏ phần ậm ừ hoặc lặp ý. Giữ khung hình giống nhau, hoặc punch-in 110–120% để che vết cắt [Splice, VEED] |
| **J-cut** | Vào cảnh mới êm | Âm thanh của cảnh sau vào trước hình 0.3–1.5 s [Adobe, VEED] |
| **L-cut** | Ra cảnh êm, giữ cảm xúc | Âm thanh cảnh trước kéo dài sang hình cảnh sau 0.5–2 s [Adobe, VEED] |
| **Cut-off (Neistat)** | Tăng nhịp, tạo hài | Cắt ngang giữa câu sang cảnh tiếp theo [Artlist, Fstoppers] |
| **Continuous thought** | Nối các địa điểm | Một câu nói được ghép từ nhiều nơi, mỗi đoạn một chỗ [Artlist] |
| **Match cut** | Chuyển cảnh "wow" | Khớp hình dạng hoặc chuyển động giữa 2 shot (cửa → cửa, nước → nước) |
| **Che bằng B-roll** | Che vết jump cut | Phủ B-roll lên audio lời nói [Splice] |

Trong `edl.json`, J/L-cut được ghi bằng `audio_lead` / `audio_tail` (giây) trên mục video. Finisher dời `atrim` tương ứng.

## 5. Âm thanh
- Thứ tự ưu tiên khi mix: **lời thoại → foley → ambience → nhạc**. [IRPR Sound]
- Mỗi cảnh nên có một lớp ambience nền (đường phố, suối, gió…), kể cả khi footage gốc đã có tiếng. Cảnh có lớp này sẽ "dày" hơn hẳn. [Epidemic Sound]
- Whoosh hoặc riser đặt ở chỗ chuyển cảnh lớn. Đừng đặt ở mọi lần cắt. [Epidemic, IRPR]
- Nhạc chừa dải trung (mid) cho giọng nói, giai điệu tối giản khi có lời thoại. [ElevenLabs]
- Khoảng lặng ngắn trước một khoảnh khắc lớn (silence → impact) làm khoảnh khắc nổi bật. [IRPR]
- Mức cụ thể xem skill `sound-designer` (thoại khoảng -16 LUFS, nhạc nền -18 đến -24 dB có ducking, master -14 LUFS).

## 6. Chữ và đồ hoạ
- Chữ trên màn hình dùng **tiết chế**: tên địa danh, thời gian ("Ngày 1 · 6:00"), câu chốt hài. [Splice]
- Lower third nằm trong vùng title-safe 80%. Phụ đề cho đoạn nói quan trọng, vì nhiều người xem tắt tiếng.

## 7. Chapters và màn hình kết thúc
- Chapters trong mô tả video: **tối thiểu 3 chương, mỗi chương ≥10 s, bắt đầu từ 0:00**. Định dạng MM:SS. [StoryBlocks]
- Vlog du lịch thường có 5–15 chương, đặt tên theo địa điểm hoặc sự kiện. Lưu ý: vlog kể chuyện liền mạch có thể bị chapters làm người xem nhảy qua mất phần cao trào. Cân nhắc dùng ít chương. [Splice, socialk.it]
- End screen của YouTube nằm trong 5–20 s cuối. Chừa khoảng 15–20 s hình "thở" (cảnh đẹp + nhạc) để gắn end screen.

## Checklist trước khi xuất
- [ ] 10 s đầu có cảnh hoặc khoảnh khắc đáng xem nhất chưa?
- [ ] Có đoạn nào trên 20 s mà không có thay đổi hình hay ý không?
- [ ] Mỗi 2–3 phút có một "vòng mở" không?
- [ ] Mọi chuyển cảnh lớn có J/L-cut hoặc âm thanh dẫn chưa?
- [ ] Lời thoại nghe rõ khi có nhạc, loudness -14 LUFS chưa?
- [ ] 15–20 s cuối có chỗ cho end screen chưa? Đã soạn chapters cho mô tả chưa?

## Nguồn
outlierkit.com/resources/youtube-hooks-and-retention · vidiq.com/blog/post/increase-audience-retention-youtube · gyre.pro · artlist.io/blog/editing-storytelling-techniques-casey-neistat · fstoppers.com/originals/tips-structuring-great-vlog-content-133011 · adobe.com/creativecloud/video/discover/j-cut-and-l-cut.html · veed.io/learn/jump-cuts · spliceapp.com/blog (travel vlog pacing, hooks, jump cuts, chapters) · sounddesign.irpr.agency · epidemicsound.com/youtube/vlog-sound-effects · storyblocks.com/resources/tutorials/how-to-add-chapters-to-youtube-video · socialk.it/en/blog/youtube-chapters-timestamps-guide
