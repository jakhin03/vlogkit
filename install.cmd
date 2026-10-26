@echo off
rem Double-click de cai VlogKit. Tham so them (vd. -Torch cpu -SkipSfx) duoc chuyen tiep cho install.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
pause
