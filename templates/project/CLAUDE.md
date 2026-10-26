# {{NAME}} — project vlog (VlogKit)

Pipeline dựng vlog 7 role, chạy local, trừ Claude Code / Claude Desktop. Bắt đầu bằng skill `/vlogkit:director`: skill này điều phối các role và nắm quy trình.

## Máy này
- VlogKit: `{{KIT}}`. Cấu hình phần cứng ở `{{KIT}}\config.json`, chạy lại `vlog doctor` khi đổi máy.
- PyTorch device: **{{DEVICE}}**. GPU: {{GPU}}
- Encoder 4K HEVC 10-bit cho Finisher: `{{ENCODER}}`
- Project HyperFrames (Animator): `{{MOTION}}`

## Quy ước thư mục
| Thư mục | Nội dung |
|---|---|
| `Videos\`, `Pictures\` | Footage gốc. **Không bao giờ sửa, ghi đè hay xoá.** |
| `Transcripts\` | `vlog transcribe Videos` → `<clip>.json/.srt` + `_ALL_TRANSCRIPTS.md` |
| `Edit\` | `_footage.md` (`vlog inventory`), kịch bản dựng, EDL, file trung gian |
| `Audio\sfx`, `Audio\music` | Âm thanh đã chọn cho bản dựng |
| `Motion\` | Animation render từ HyperFrames (`vlog motion render`) |
| `Export\` | Bản xuất cuối |

## Ghi chú riêng của project
<!-- Claude và người dùng bổ sung ở đây: máy quay đã dùng, nhân vật, câu chuyện, phong cách, nhạc đã chọn... -->
