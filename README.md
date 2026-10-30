# VlogKit

Pipeline dựng vlog **7 role**, chạy local trên Windows, chỉ Claude chạy trên cloud.
Cài một lệnh trên máy mới, tạo project mới một lệnh, và có sẵn nền móng cho multi-agent.

| Role | Công cụ | Chạy ở đâu |
|---|---|---|
| Viewer | Claude Desktop / Claude Code (xem frame qua ffmpeg) | Claude |
| Transcriber | **PhoWhisper-large** (faster-whisper, chính) + Parakeet CTC 0.6B VI + KenLM (nhanh) | local (CPU/CUDA) |
| Subtitles | `vlog subs` + Subtitle Edit (duyệt) + đốt phụ đề Be Vietnam Pro | local |
| Comedy editor / Designer | skill + subagent: punch-in, freeze + chữ, meme caption, style guide, chỉnh màu | Claude |
| Reviewer | `vlog review`: loudness, im lặng, khung đen, cắt ngang từ, contact sheet | local |
| Animator | HyperFrames (HTML → MP4/ProRes 4K) | local (headless Chrome) |
| B-roll researcher | Claude in Chrome | Chrome của bạn |
| Sound designer | AudioLDM2 / Stable Audio Open | local (CPU/CUDA) |
| Finisher | FFmpeg (NVENC / QSV / AMF / x265, tự chọn) | local |
| Director | Claude Code + plugin `vlogkit` | Claude |

## Cài trên máy mới
Yêu cầu: Windows 10/11 x64, khoảng 15 GB trống, có internet. Claude Code nên cài trước để đăng ký plugin.

```powershell
git clone <repo-url> C:\VlogKit          # hoặc chép nguyên thư mục bằng USB
C:\VlogKit\install.cmd                   # hoặc: powershell -ExecutionPolicy Bypass -File C:\VlogKit\install.ps1
```
- Đặt ở **đường dẫn không dấu, không khoảng trắng**. NeMo và ffmpeg dễ lỗi khi đường dẫn có dấu.
- Có thể chạy lại bao nhiêu lần cũng được. Bước nào đã xong thì installer tự bỏ qua.
- Tuỳ chọn:
  - `-Torch cpu|cuda`: mặc định tự nhận diện qua `nvidia-smi`.
  - `-ModelsFrom D:\models`: copy model từ USB thay vì tải lại 2.6 GB.
  - `-SkipSfx`, `-SkipModels`, `-SkipPlugins`.
- Không cần Visual Studio Build Tools: `wheels/` có sẵn KenLM build cho Python 3.11 x64.

## Dùng
```powershell
vlog new "D:\Vlog\Da Lat 2027" -Name "Đà Lạt 2027"   # tạo cấu trúc project + CLAUDE.md + project motion
cd "D:\Vlog\Da Lat 2027"                             # chép footage vào Videos\, ảnh vào Pictures\
vlog inventory                                       # -> Edit\_footage.md
vlog transcribe Videos                               # -> Transcripts\
claude                                               # rồi gõ /vlogkit:director
```

| Lệnh | Việc |
|---|---|
| `vlog doctor` | Kiểm tra máy, chọn encoder tốt nhất, ghi `config.json` |
| `vlog transcribe2 Videos` | Transcript PhoWhisper (chính xác hơn), glossary ở `Edit\glossary.txt` |
| `vlog render [--subs] [--final] [--vertical]` | Dựng từ `Edit\edl.json`: proxy 1080p / 4K / Shorts 9:16 |
| `vlog export` | Gói dự án FCPXML 1.9 (V1 + covers + overlay alpha + audio) → `Export
le\`, import vào DaVinci Resolve/Final Cut |
| `vlog subs` | Phụ đề theo timeline → `Edit\subs.srt` (sửa bằng Subtitle Edit) |
| `vlog review [file]` | Kiểm tra kỹ thuật + nhịp bản dựng |
| `vlog beats <nhạc>` | BPM, beat, điểm nhấn để cắt theo nhạc |
| `vlog sfx "<prompt>" --n 3 --out Audio\sfx` | Tạo sound effect |
| `vlog motion preview` / `vlog motion render` | Preview và render animation của project |
| `vlog motion batch [jobs.json] [--force]` | Render hàng loạt overlay có biến (meme, thẻ đếm, chapter…) thành ProRes alpha 4K |
| `vlog update` | `git pull` rồi cài lại phần thay đổi |

## Cấu trúc repo
```
install.ps1 / install.cmd     bộ cài
bin/vlog.ps1, vlog.cmd        CLI
scripts/                      transcribe.py, sfx.py, render_edl.py, qa_cut.py, export_edl.py...
requirements/                 phiên bản Python đã kiểm chứng (torch cài riêng theo CPU/CUDA)
wheels/                       kenlm build sẵn (cp311 win_amd64)
templates/project/CLAUDE.md   template project
templates/motion/             thư viện composition HyperFrames dùng lại (meme, callout, bản đồ hành trình,
                              thẻ cầu thủ, kinetic...); `vlog new` tự chép vào project motion. Xem README.md trong đó
plugin/                       plugin Claude Code: skills/ (6 role) + agents/ (5 subagent)
.claude-plugin/marketplace.json
--- tạo khi cài, không đưa vào git ---
venvs/  models/  motion/  sfx-library/  config.json
```

## Multi-agent
- Skill `vlogkit:director` điều phối. Các subagent `vlog-transcriber`, `vlog-animator`, `vlog-sound-designer`, `vlog-broll-researcher`, `vlog-finisher` làm từng phần việc.
- Tất cả trao đổi qua **một hợp đồng chung `Edit/edl.json`** (schema trong `plugin/skills/director/SKILL.md`). Nhờ vậy có thể chạy song song, hoặc sau này chuyển sang automation (Claude Agent SDK, hàng đợi job) mà không phải đổi cách các role nói chuyện với nhau.

## Phiên bản đã kiểm chứng (2026-10)
Python 3.11.9, torch 2.14.1 (CPU), nemo_toolkit 3.0.0, kenlm 0.2.0, pyctcdecode 0.5.0, faster-whisper 1.2.1 + ctranslate2 4.8.4 (PhoWhisper-large CT2), diffusers 0.32.2 + transformers 4.49.0 (bản mới hơn làm hỏng AudioLDM2), HyperFrames 0.8.200, FFmpeg 9, Node 24, Subtitle Edit, font Be Vietnam Pro (OFL, trong `fonts/`).

Chưa kiểm chứng: bản CUDA (`-Torch cuda`), vì chưa có máy NVIDIA để thử.

## License của model
- Parakeet: NVIDIA Open Model License (dùng thương mại được).
- AudioLDM2: phi thương mại.
- Stable Audio Open: Stability Community License (miễn phí khi doanh thu dưới 1 triệu USD/năm).
