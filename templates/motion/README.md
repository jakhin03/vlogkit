# Thư viện motion template (từ vlog Hòa Bình 2026)

Nguồn: `templates\motion\compositions\*.html`; `vlog new` chép vào `C:\VlogKit\motion\<slug>\compositions\` (khung thiết kế 1920x1080, `vlog motion batch` tự render landscape-4k, ProRes 4444 alpha, 30 fps).
Style gốc: Be Vietnam Pro Black, viền ink, bóng cứng, màu sun/orange/teal/red. Mỗi job = `{comp, out, vars}` trong `Edit\motion_jobs.json` của project. Phần dưới là tài liệu từng template (ví dụ lấy từ project Hòa Bình).

## Cách hoạt động của `vlog motion batch`
Mỗi mục trong `motion_jobs.json`: `{"comp": "<tên file không .html>", "out": "v5/xxx.mov", "vars": {...}}`. `vars` được ghi ra JSON và truyền bằng `--variables-file`, composition đọc qua `window.__hyperframes.getVariables()`. Số/chuỗi dùng nguyên; mảng/đối tượng có thể truyền là mảng JSON thật hoặc chuỗi JSON (template nào cũng tự parse cả hai). Nên dùng **chuỗi JSON** nếu mảng chỉ có 1 phần tử (PowerShell 5.1 có thể làm phẳng).
**Thời lượng file cố định** (ghi ở mỗi template). Tham số `hold`/`end` chỉ quyết định lúc hiệu ứng tự thoát; EDL `duration` của overlay nên đặt = thời điểm thoát + 0.25 để cắt phần còn lại (render file dài hơn cần thiết chỉ tốn thời gian render).
Lưu ý thời gian render trên máy này: 3 đến 10 s clip khoảng 3 đến 8 phút/clip khi CPU đang bận. Với `route` (10 s) dài nhất.

Vị trí mọi toạ độ `x`, `y`, `r` tính theo khung **1920x1080** (như callout), không phải 4K.

---
## 1. `knock` (C1) — "CỐC! CỐC! CỐC!!"
File: `compositions/knock.html`, 3.2 s. Ví dụ job:
`{"comp":"knock","out":"v5/c1_knock.mov","vars":{"x":960,"y":420,"t1":0.3,"t2":0.85,"t3":1.4,"sub":"Gõ cửa lịch sự (cực kỳ)"}}`

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `text` | `CỐC!` | chữ nhịp 1 và 2 |
| `text3` | `CỐC!!` | chữ nhịp 3 (to nhất, nổ đỏ) |
| `t1,t2,t3` | 0.3, 0.85, 1.4 | giây của 3 tiếng gõ trong file (chữ bật đúng giây này) |
| `x,y` | 960, 420 | tâm cụm chữ; ba vụ nổ trải ngang -440/-10/+420 px quanh `x` |
| `scale` | 1 | phóng/thu cả cụm |
| `sub` | rỗng | khối vàng phụ xuất hiện sau nhịp 3 |

Mỗi nhịp: vụ nổ comic (vàng, cam, đỏ) + tia + chữ nảy, khung rung (biên độ tăng 10, 18, 26 px). Tiếng gõ trong clip gốc của Pocket 3 (4:52) cần được canh bằng cách đặt overlay `at = (giây gõ 1 trong video) - t1` và chỉnh `t1..t3` theo khoảng cách ba tiếng gõ thật (đo bằng waveform hoặc PhoWhisper).
Gợi ý cho comedy-editor: thêm `punch_in` 1.08 ngắn ở đoạn video tại 3 nhịp (nếu tách thành 3 đoạn rất ngắn).

**SFX**: thư viện **chưa có tiếng gõ cửa**. Đề xuất (không tải): `knock_door.mp3` (3 cú gõ cửa gỗ, 1 đến 2 s) hoặc 1 tiếng `knock_single.mp3` lặp 3 lần. Tạm dùng `C:\VlogKit\sfx-library\comedy\bonk.mp3` (gain thấp) tại 3 giây `t1,t2,t3` hoặc `pop.mp3`. Nếu tiếng gõ thật trong clip nghe rõ thì không cần SFX, chỉ thêm `bonk` rất nhỏ ở nhịp 3.

---
## 2. `slipper` (D2) — dép rơi
File: `compositions/slipper.html`, 3.8 s.
Ý tưởng sau research (hài kiểu "replay thể thao + sticker"): chớp trắng + khung freeze, vòng đỏ vẽ tay khoanh chiếc dép, vạch tốc độ, **quỹ đạo nét đứt vàng + mũi tên** theo hướng dép bay, nhãn "BAY MÀU" đóng xuống, chữ lớn "DÉP ƠI…" gõ dần có dấu chấm lửng, rung nhẹ.
Job: `{"comp":"slipper","out":"v5/d2_dep.mov","vars":{"x":900,"y":450,"r":110,"x2":1000,"y2":800,"text":"DÉP ƠI…","tag":"BAY MÀU","sub":"Hậu: lực đẩy 100%","pos":"top"}}`

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `x,y,r` | 960, 540, 110 | tâm và bán kính vòng quanh chiếc dép (tại lúc dép rời chân) |
| `x2,y2` | x+80, y+280 | điểm rơi, nơi mũi tên chỉ tới (cũng là chỗ đặt nhãn) |
| `text` | `DÉP ƠI…` | chữ chính (dấu `…` cuối tự thành nhịp riêng) |
| `tag` | `BAY MÀU` | nhãn đỏ nghiêng; để rỗng thì ẩn |
| `sub` | rỗng | dòng phụ ink dưới chữ |
| `pos` | `top` | `top` hoặc `bottom` cho chữ chính |
| `flash` | 1 | chớp trắng lúc đầu (đặt 0 nếu overlay đã đúng khoảnh khắc freeze) |

**Gợi ý cho renderer / EDL (editor)**: cắt đoạn egg1/egg2 thành 3 mục `video`:
1. đến sát lúc đẩy: `speed` 1.0;
2. 1.0 đến 1.5 s quanh cú đẩy và dép bay: `speed: 0.5` (hạn chế dưới 0.5: tiếng sẽ câm, `speed < 0.5` bị `volume=0`; 0.5 vẫn còn tiếng chậm vui tai) và `punch_in` 1.12 (`punch_x/punch_y` về phía dép);
3. đoạn cuối slow-mo có `"freeze": 2.0`: dừng khung dép đang bay trong lúc overlay chạy.
Overlay `at` = thời điểm bắt đầu slow-mo (chớp trắng trùng nhịp bay), `duration` 3.6 (hoặc 3.8). Toạ độ `x,y` lấy từ khung frame của footage tại lúc dép rời chân (xem contact sheet của scout); nếu dép di chuyển trong lúc slow-mo thì dùng `callout_long` với `track` thay thế.
**SFX**: `whoosh.mp3` lúc dép bay, rồi `record_scratch.mp3` ở lúc freeze (đầu overlay), `boing.mp3` hoặc `sad_trombone.mp3` khi chữ "DÉP ƠI…" hiện đủ (khoảng +1.0 s). Chưa có "wheee / slide whistle" (đề xuất `slide_whistle_down.mp3` cho đường rơi nếu muốn).

---
## 3. `route` (E3) — tiến trình "H. Kim Bôi → TP. Hòa Bình"
File: `compositions/route.html`, 10 s (đọc phần "Thoát"). Bản đồ **cách điệu**, không phải bản đồ thật: Kim Bôi nằm phía tây nam TP. Hòa Bình (~35 đến 40 km theo QL6/ĐT12B), nên đường vẽ từ dưới-trái đi lên trên-phải, có núi và sông. Xe là **MPV xanh lá nhìn ngang (SVG tự vẽ, mô phỏng VinFast Limo Green: thân cao, cửa sổ lớn, đèn nóc vàng)**, chạy dọc đường (tự nghiêng theo dốc), rung nhẹ.
Thẻ giấy paper viền ink bóng cứng, header teal, đồng hồ vàng góc phải.

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `mode` | `travel` | `travel` (xe chạy A→B + thanh còn bao nhiêu km), `steps` (xe đã tới, chỉ các mốc), `full` (chạy rồi chuyển sang các mốc) |
| `from`, `to` | `H. KIM BÔI`, `TP. HÒA BÌNH` | nhãn điểm đi / đến |
| `title` | `HÀNH TRÌNH · NGÀY 2` | header |
| `clock` | rỗng | giờ góc phải header (vd `9:24`) |
| `t_from`, `t_to` | rỗng | giờ nhỏ dưới ghim đi / ghim đến |
| `km` | 38 | quãng đường (số đếm ngược "Còn N km") |
| `drive` | 3.2 | số giây xe chạy hết tuyến |
| `steps` | `["Đến TP. Hòa Bình","Ăn trưa","Check-in khách sạn","Đi ngủ 😴"]` | JSON mảng 4 mốc (1 đến 4) |
| `clocks` | `["","","",""]` | JSON mảng giờ từng mốc (rỗng = ẩn) |
| `active` | 4 | số mốc đã tích xong (mode steps/full); mốc cuối được tích là mốc "hiện tại" (nền vàng, nhấp nháy), các mốc sau mờ |
| `pos` | `center` | `top`/`center`/`bottom` |
| `hold` | 0 (tự tính) | giây bắt đầu thoát |

Ba cách dùng cho E3:
- **9:24 (trên đại lộ hàng cọ)**: `{"comp":"route","out":"v5/e3_route_a.mov","vars":{"mode":"travel","title":"HÀNH TRÌNH · NGÀY 2","t_from":"8:20","t_to":"9:24","km":38,"drive":3.2}}`. Hiệu ứng xong ở khoảng **4.5 s** (xe chạy 0.8 đến 4.0, nổ "ĐẾN NƠI!" 4.0, thoát tự tính ~5.4 s). Đặt EDL duration 5.2.
- **9:33 (các mốc)**: `{"mode":"steps","active":4,"clocks":["9:24","","","9:33"]}` cho "Đến TP. Hòa Bình → Ăn trưa → Check-in khách sạn → Đi ngủ 😴" xuất hiện lần lượt cách nhau 0.75 s, kết thúc tại ~5.6 s, EDL duration 5.9. Bản "dừng ở Check-in" chỉ cần `active: 3`.
- **Gộp một lần**: `mode: full` (~9.7 s).
Biểu tượng 😴 trong tên mốc là emoji chữ; xem phần "Kiểm tra" nếu thấy khung vuông. Có thể đặt `pos: bottom` nếu muốn nhường cảnh đại lộ.
**SFX**: `whoosh.mp3` lúc thẻ bật, `ding.mp3` khi "ĐẾN NƠI!", `pop.mp3` nhỏ cho mỗi mốc tích. Đề xuất bổ sung (không tải): `car_horn_beep.mp3` (còi xe ngắn) khi xe tới ghim, `engine_loop.mp3` nhỏ trong lúc xe chạy.

---
## 4. `skills` (E7) — "KỸ NĂNG MỚI ĐÃ MỞ KHÓA"
File: `compositions/skills.html`, 7 s. Cột thẻ game ở bên trái (hoặc phải): tiêu đề ink-vàng, tên nhân vật, mỗi thẻ có ổ khoá nhỏ **bật mở** (quai khoá bay lên), biểu tượng SVG, "KỸ NĂNG MỚI", tên kỹ năng, thanh Lv đầy dần, nhãn "+EXP", tia lấp lánh. Cuối cùng khối giấy so sánh "💩 Khánh chiên gia VS 👑 Hậu" + dòng phụ.

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `title` | `KỸ NĂNG MỚI ĐÃ MỞ KHÓA` | tiêu đề |
| `who` | `Kỹ sư Hậu vui vẻ` | dòng nhỏ dưới tiêu đề (rỗng = ẩn) |
| `items` | kéo rèm + phá khóa | JSON mảng tối đa 3: `{"icon":"curtain\|lock\|wrench\|star\|plug","name":"Kéo rèm","lv":"Lv.9","sub":"tuỳ chọn thay chữ KỸ NĂNG MỚI"}`. `lv` chứa `MAX` thì thanh đầy 100% |
| `a`, `b` | `Khánh chiên gia`, `Hậu` | hai vế so sánh dòng cuối |
| `a_emoji` | `poop` | `poop` (cục 💩 SVG, tự vẽ) hoặc `none` |
| `final_sub` | `Phá khóa: Khánh chiên gia chỉ là 💩 với Hậu` | dòng phụ (rỗng = ẩn) |
| `side` | `left` | `left`/`right` bên đặt cột (tránh người trong khung) |
| `gap` | 1.2 | giây giữa hai thẻ |
| `hold` | 6.7 | giây thoát |

Mặc định: thẻ 1 vào 0.7 s, thẻ 2 vào 1.9 s, khối so sánh vào 3.2 s, thoát 6.7 s. Rút ngắn: `"gap":0.9,"hold":5.0`; EDL duration = `hold + 0.25`.
Ví dụ: `{"comp":"skills","out":"v5/e7_skills.mov","vars":{"side":"left","items":"[{\"icon\":\"curtain\",\"name\":\"Kéo rèm\",\"lv\":\"Lv.9\"},{\"icon\":\"lock\",\"name\":\"Phá & mở khóa\",\"lv\":\"Lv.MAX\"}]"}}`
Gợi ý cắt: thẻ 1 trùng câu "kéo rèm" trong lời Thành pê đê (đặt `at` overlay = giây câu đó - 0.7), thẻ 2 trùng "mở khóa" (chỉnh `gap` cho khớp), khối so sánh trùng câu "chỉ là 💩".
**SFX**: `ding.mp3` mỗi lần mở khoá (at + 0.4 và + 0.4 + gap), `pop.mp3` cho khối so sánh, `vine_boom.mp3` ở câu so sánh. Đề xuất bổ sung: `level_up_chime.mp3` hoặc `achievement_unlock.mp3` (kiểu game), `fart_whoopee.mp3` (cho "💩", chỉ khi muốn hài thô).

---
## 5. `qmarks` + `dialog3` (B2)
### 5a. `qmarks` — "???" phản ứng
File: `compositions/qmarks.html`, 2.4 s. Dấu hỏi bật lệch nhịp (cái giữa to hơn), lắc, kèm giọt mồ hôi.

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `x,y` | 960, 380 | tâm cụm (đặt gần đầu người phản ứng) |
| `count` | 3 | 1 đến 5 dấu hỏi |
| `size` | 230 | cỡ chữ (px) |
| `color` | `sun` | `sun`/`red`/`white` |
| `sweat` | 1 | giọt mồ hôi |
| `t` | 0.05 | giây bắt đầu; `hold` 2.15 giây thoát |

### 5b. `dialog3` — chú thích hội thoại nhiều nhịp
File: `compositions/dialog3.html`, 10 s. Mỗi nhịp thay nhịp trước (nhịp mới vào lúc `at`, nhịp cũ thoát cùng lúc), kèm thẻ tên người nói; nhịp có `"qm":true` thì **???** bật ra cạnh bong bóng (như 5a).

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `lines` | 3 nhịp mặc định (dưới) | JSON mảng tối đa 5 `{"who","text","at","bg","qm"}`; `bg`: `sun/teal/orange/red/ink`; `who` rỗng = không thẻ tên |
| `pos` | `bottom` | `top`/`center`/`bottom` |
| `end` | 8.2 | giây thoát của nhịp cuối |

Mặc định B2: (1) `Anh Thành VD10` "Kể chuyện người yêu…" at 0.1; (2) `Cả xe` "Ủa? Nghe bảo chia tay rồi mà?" at 2.3 (nền teal); (3) `Anh Thành VD10` "Chia tay… nhưng quay lại rồi" at 4.8 + `qm`. **Canh `at` theo từ PhoWhisper**, và đặt overlay `at` = thời điểm câu 1 - 0.1. EDL duration = `end + 0.25`. Muốn thêm chớp "???" độc lập (reaction khác): job `qmarks` riêng.
**SFX**: `vine_boom.mp3` ở nhịp 3 (+0.45 s, đúng lúc ??? bật), `record_scratch.mp3` ở nhịp 2 ("Ủa?"), `pop.mp3` nhỏ mỗi nhịp.

---
## 6. `mask` (B3) — khẩu trang + "NỞ PHỔI"
File: `compositions/mask.html`, 2.8 s. Icon khẩu trang **vẽ SVG** (không phụ thuộc emoji 😷): mặt vàng nhíu mày, khẩu trang trắng xanh, giọt mồ hôi; phồng xẹp như đang thở gấp; hạt bụi nâu bay vào; chữ "NỞ PHỔI" nảy từng chữ (trắng viền ink, cùng kiểu `kinetic`).

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `text` | `NỞ PHỔI` | chữ |
| `sub` | rỗng | dòng phụ ink |
| `x,y,size` | 560, 520, 300 | tâm và cỡ icon |
| `text_pos` | `right` | `right` (cạnh icon) / `bottom` (dưới đáy khung) |
| `hold` | 2.55 | giây thoát |

Ghép B3: nhịp 3:22 dùng `kinetic` có sẵn `{"text":"BỤI QUÁ","pos":"bottom","size":"big"}` (2.4 s); 3:24 dùng `mask` (đặt `x` lệch khỏi mặt người).
**SFX**: `pop.mp3` lúc icon, `crickets.mp3` hoặc ho (đề xuất `cough_dust.mp3` — chưa có).

---
## 7. Callout (C2, D6, E10, v.v.)
Đã có `callout.html` (3 s): biến `x,y` (tâm), `r` (bán kính), `shape` circle/arrow/both, `text`, `sub`, `color` sun/red/teal, `side`, và **`track`** (mảng keyframe `[[t,x,y,r?],...]` để vòng bám theo vật chuyển động).
**Mới `callout_long.html` (7 s)**: giữ nguyên mọi biến của callout, thêm:
- `hold` (giây bắt đầu thoát, 1 đến 6.75, mặc định 3): để "giữ lâu hơn 2 đến 3 s" (D6 c_belly) đặt `hold: 5.5`; EDL duration = `hold` + 0.25;
- `more`: JSON mảng vòng phụ `[[x,y,r],...]` (tối đa 6) vẽ lần lượt sau vòng chính, **cùng màu**, dùng cho C2 "khoanh tròn các tay cầm".

Cách chuyển `c_belly` cũ (callout, `x, y` đang ở bụng) sang bản mới: dời `y` xuống vùng khoá quần (+~110 đến 140 px tuỳ khung hình), giữ `r` nhỏ hơn (~80 đến 90), đổi `comp` sang `callout_long`, thêm `"hold": 5.5`, `"text": "Bọc nước mía tràn viền"`.
Ví dụ C2: `{"comp":"callout_long","out":"v5/c2_tay_cam.mov","vars":{"x":820,"y":640,"r":85,"more":[[1090,650,85],[1330,620,80]],"shape":"circle","color":"sun","text":"Anh em rất đam mê thể thao","hold":4.5,"side":"top"}}`
Chồng overlay: callout thứ hai chồng thời gian cũng được vì nền trong suốt.

---
## Kiểm tra / lưu ý chung
- `Motion\v5\test_*.mov` là mẫu để xem; render lại bản thật bằng `vlog motion batch Edit\motion_jobs.json` (hoặc file jobs v5), thêm `--force` khi chỉnh template.
- Emoji trong chuỗi `steps`, `final_sub` phụ thuộc font hệ thống; xem contact sheet để biết có hiển thị không. Với 💩 trong khối so sánh và 😷 đã chuyển thành SVG để chắc chắn.
- Không có tên người ngoài biệt danh trong plan v5. Style: thẻ nghiêng nhẹ, bóng cứng, viền ink.
- Tất cả overlay trong suốt; vị trí mặc định né 10% mép (title-safe).

---
## 8. Hệ thống hành trình (v5.2, 28.10.2026) — kế hoạch ở `Edit/_v5/journey_plan.json`, nghiên cứu ở `journey_research.md`
Hình học và xe dùng chung: `C:\VlogKit\motion\hoa-binh-2026\compositions\components\journey_geo.js` (`window.JG`: toạ độ tam giác Hà Nội 0.82,0.22 · Kim Bôi 0.46,0.80 · TP. Hòa Bình 0.18,0.30; đường cong từng chặng; sơ đồ nội thành; xe VinFast; icon SVG; hàm bỏ emoji). Route, route_hud, route_overview đều nạp file này nên hình không lệch nhau. Tất cả km hiển thị có "~".

### `route.html` (7 s, `hold` = giây thoát, EDL duration = hold + 0.25)
Biến mới: `layout` (`card` | `strip`), `leg` (`hn_kb` | `kb_hb` | `hb_hn`; trống = tuyến cũ), `p_from`/`p_to` (xe chạy một phần), `arrive` (false = không nổ "ĐẾN NƠI!"), `burst`, `label` ("Còn ~39 km" thay số đếm ngược), `ghost` (JSON mảng chặng đã đi, vẽ vàng mờ), `scale` (0.5–1), `drive` (mặc định 2.4), `steps` 1–5 mốc (bỏ emoji, icon SVG theo từ khoá: ngủ/ăn/check/đến), mặc định `pos: top`. `layout: strip` = checklist một hàng pill 520 px ở góc phải trên (x1330–1850, y70–~250), tick từng mốc cách 0.3 s.
Hold tự tính: card `0.8 + drive + (arrive ? 1.4 : 0.9)`; strip `0.4 + (N−1)·0.3 + 1.3`.
Ví dụ: `{"layout":"card","leg":"hn_kb","title":"HÀNH TRÌNH · NGÀY 1","from":"HÀ NỘI","to":"H. KIM BÔI","p_from":0,"p_to":0.5,"clock":"13:18","label":"Còn ~39 km","arrive":false,"scale":0.75,"pos":"top","drive":3.0,"hold":4.7}`.

### `route_hud.html` (mới, 5 s)
`mode: run` = pill 520 px: nhãn trên cùng (`km_left`), giờ (`clock`), 2 ghim + đường nét đứt + xe chạy `p_from`→`p_to` (`drive` s), tên ở đáy (`from`/`to`, dạng "TÊN · giờ"), `arrive_text` = nhãn đỏ nổ ở đích (dưới pill). `mode: chip` = "A → B" gọn (`left`, `right`, `tag` ~km, `burst`). `corner`: `tr` (right 70, top 84) | `tl` | `mr` (top 340). Hold mặc định: run `0.5 + drive + (badge ? 1.1 : 0.7)`, chip 2.2 (2.8 nếu có burst).

### `route_overview.html` (mới, 5 s)
Mini-map 520 px ở góc: `focus: 3day` (tam giác; `done` = JSON mảng chặng đã đi → vàng đặc, còn lại nét đứt; `now` = nút nhấp nháy + xe nhỏ) hoặc `focus: city` (Khách sạn · Thủy điện · Phố · Messenger · Hưng Nổ, `now` = id nút, `done` bỏ qua vì tô theo thứ tự). `stats` = tối đa 3 chip (tổng kết cuối). `hold` 2.95–3.95.

### `lower.html`
Biến mới: `lift` (mép dưới, mặc định 150 = bản cũ giữ nguyên; v5 dùng 190), `burst` (nhãn đỏ "ĐẾN NƠI!"), `clock` + `km` (ghép dòng phụ nếu `sub` trống). Các tem v2/v4 đã render giữ nguyên; tem v5 là job `j_lt_*` mới.

### `meme*.html`
Biến mới `side` (`center` mặc định | `left` | `right`) để né mặt/chủ thể. Ngắt dòng meme nay theo cụm từ (hàm `_split45` trong build_edl_v5.py, danh sách `_NOBREAK`).

Quy tắc đặt: mini-map chương ở `tr` 3–4 s, thẻ lớn chỉ trên cảnh đường không thoại, HUD/chip/checklist ở `tr` (hoặc `tl`/`mr` nếu va), không bao giờ y > 918. SFX: whoosh −18 dB khi mini-map/thẻ vào, ding −14..−16 dB khi ĐẾN NƠI/CHECK-IN/ĐÃ VỀ, pop −18 dB cho tick checklist.
