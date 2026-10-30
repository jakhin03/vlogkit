<#
  vlog — CLI của VlogKit.

    vlog doctor                     Kiểm tra máy, nhận diện GPU + encoder tốt nhất, ghi config.json
    vlog new <thư mục> [-Name ...]  Tạo project vlog mới (cấu trúc thư mục + CLAUDE.md + project HyperFrames)
    vlog inventory [thư mục]        Thống kê footage (codec, độ phân giải, fps, thời lượng) -> Edit\_footage.md
    vlog transcribe <...>           Transcriber (Parakeet tiếng Việt), tham số giống scripts\transcribe.py
    vlog sfx "<prompt>" [...]       Sound designer, tham số giống scripts\sfx.py
    vlog render [--final|--vertical] Finisher: render Edit\edl.json (proxy 1080p / 4K / Shorts 9:16)
    vlog motion [preview|render]    Mở preview / render 4K project HyperFrames của project hiện tại
    vlog motion batch [jobs.json] [--force]  Render hàng loạt overlay ProRes alpha 4K (mặc định Edit\motion_jobs.json)
    vlog export [--edl X] [--out DIR] Xuất gói dự án FCPXML 1.9 cho DaVinci Resolve/Final Cut (Export\nle\)
    vlog update                     git pull + chạy lại install.ps1
#>
# Không dùng param(): PowerShell sẽ nuốt các cờ kiểu --out/--force thay vì chuyển cho script Python
$Command = if ($args.Count) { [string]$args[0] } else { "help" }
# [object[]] giữ dạng mảng kể cả khi chỉ có 1 tham số (nếu không, @Rest sẽ splat chuỗi thành từng ký tự)
[object[]]$Rest = if ($args.Count -gt 1) { $args[1..($args.Count - 1)] } else { @() }
# "Continue": PS 5.1 coi stderr của chương trình ngoài (ffmpeg, pip) là lỗi chết nếu để "Stop"
$ErrorActionPreference = "Continue"
$Kit = Split-Path $PSScriptRoot -Parent
$ConfigFile = Join-Path $Kit "config.json"
$env:PYTHONIOENCODING = "utf-8"
$env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")

function Get-Config { if (Test-Path $ConfigFile) { Get-Content $ConfigFile -Raw | ConvertFrom-Json } else { $null } }
function Find-Project([string]$start = (Get-Location).Path) {
    # Đi ngược lên tìm thư mục có .vlogkit.json
    $d = Get-Item $start
    while ($d) { if (Test-Path (Join-Path $d.FullName ".vlogkit.json")) { return $d.FullName }; $d = $d.Parent }
    return $null
}
function Get-Slug([string]$text) {
    $n = $text.Normalize([Text.NormalizationForm]::FormD) -replace '\p{Mn}', '' -replace 'đ', 'd' -replace 'Đ', 'D'
    return (($n.ToLower() -replace '[^a-z0-9]+', '-').Trim('-'))
}

function Test-Encoder($name, [string[]]$encArgs, [string[]]$pre = @()) {
    $out = Join-Path $env:TEMP "vlogkit-enc-test.mp4"
    $a = $pre + @("-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=3840x2160:rate=30:duration=1", "-pix_fmt", "p010le") + $encArgs + @($out)
    & ffmpeg @a 2>$null | Out-Null
    $ok = ($LASTEXITCODE -eq 0) -and (Test-Path $out) -and ((Get-Item $out).Length -gt 0)
    Remove-Item $out -ErrorAction SilentlyContinue
    return $ok
}

function Invoke-Doctor {
    $rows = New-Object System.Collections.ArrayList
    function Row($what, $value, $ok) { [void]$rows.Add([pscustomobject]@{ Mục = $what; "Trạng thái" = $(if ($ok) { "OK" } else { "THIẾU" }); "Chi tiết" = $value }) }
    $py = & py -3.11 -c "import sys;print(sys.version.split()[0])" 2>$null; Row "Python 3.11" $py ($LASTEXITCODE -eq 0)
    $node = node --version 2>$null; Row "Node.js" $node ([bool]$node)
    $ff = (ffmpeg -version 2>$null | Select-Object -First 1) -replace 'Copyright.*', ''; Row "FFmpeg" $ff ([bool]$ff)
    $hf = hyperframes --version 2>$null | Select-Object -First 1; Row "HyperFrames" $hf ([bool]$hf)
    $cl = claude --version 2>$null; Row "Claude Code" $cl ([bool]$cl)
    foreach ($v in "asr", "sfx") { $p = Join-Path $Kit "venvs\$v\.vlogkit-installed"; Row "venvs\$v" $(if (Test-Path $p) { Get-Content $p }) (Test-Path $p) }
    $nemo = Join-Path $Kit "models\parakeet-ctc-0.6b-vi.nemo"; Row "Model Parakeet" $(if (Test-Path $nemo) { "{0:N1} GB" -f ((Get-Item $nemo).Length / 1GB) }) (Test-Path $nemo)

    # GPU cho PyTorch
    $device = "cpu"; $gpu = (Get-CimInstance Win32_VideoController | ForEach-Object Name) -join ", "
    $asrPy = Join-Path $Kit "venvs\asr\Scripts\python.exe"
    if (Test-Path $asrPy) { $device = (& $asrPy -c "import torch;print('cuda' if torch.cuda.is_available() else 'cpu')" 2>$null | Select-Object -Last 1) }
    Row "GPU" "$gpu → PyTorch: $device" $true

    # Encoder 4K 10-bit HEVC: thử lần lượt từ nhanh đến chậm
    $encoders = @(
        @{ Name = "hevc_nvenc"; Args = @("-c:v", "hevc_nvenc", "-preset", "p5", "-cq", "19"); Pre = @() },
        @{ Name = "hevc_qsv";   Args = @("-c:v", "hevc_qsv", "-global_quality", "20"); Pre = @() },
        @{ Name = "hevc_amf";   Args = @("-c:v", "hevc_amf", "-quality", "quality", "-qp_i", "20", "-qp_p", "22"); Pre = @() },
        @{ Name = "libx265";    Args = @("-c:v", "libx265", "-crf", "18", "-preset", "medium"); Pre = @() }
    )
    $enc = $null
    if ($ff) { foreach ($e in $encoders) { if (Test-Encoder $e.Name $e.Args $e.Pre) { $enc = $e; break } } }
    Row "Encoder 4K HEVC 10-bit" $(if ($enc) { "$($enc.Name)  $($enc.Args -join ' ')" }) ([bool]$enc)

    $cfg = [ordered]@{
        kit = $Kit; device = $device; gpu = $gpu
        encoder = $(if ($enc) { $enc.Name }); encoderArgs = $(if ($enc) { $enc.Args -join " " })
        hyperframesWorkers = 1  # render song song hay lỗi trên máy yếu; tăng lên nếu máy khoẻ
        checkedAt = (Get-Date).ToString("s")
    }
    $cfg | ConvertTo-Json | Set-Content $ConfigFile -Encoding UTF8
    $rows | Format-Table -AutoSize | Out-String -Width 200 | Write-Host
    Write-Host "Đã ghi $ConfigFile"
}

function Invoke-New([string]$Path, [string]$Name) {
    if (-not $Path) { throw "Dùng: vlog new <thư mục project> [-Name `"Tên vlog`"]" }
    $cfg = Get-Config; if (-not $cfg) { Invoke-Doctor; $cfg = Get-Config }
    $proj = [IO.Path]::GetFullPath($Path)
    if (-not $Name) { $Name = Split-Path $proj -Leaf }
    $slug = Get-Slug $Name
    foreach ($d in "Videos", "Pictures", "Transcripts", "Edit", "Audio\sfx", "Audio\music", "Motion", "Export") {
        New-Item -ItemType Directory -Force (Join-Path $proj $d) | Out-Null
    }
    # Project HyperFrames đặt trong VlogKit (đường dẫn không dấu); output render ghi về <project>\Motion
    $motion = Join-Path $Kit "motion\$slug"
    if (-not (Test-Path (Join-Path $motion "index.html"))) {
        New-Item -ItemType Directory -Force (Join-Path $Kit "motion") | Out-Null
        Push-Location (Join-Path $Kit "motion")
        # Skill HyperFrames đã có qua plugin hyperframes@hyperframes, không cho init chép thêm bản trùng
        $env:HYPERFRAMES_SKIP_SKILLS = "1"
        try { hyperframes init $slug --example blank --resolution landscape-4k --non-interactive | Out-Null } finally { Pop-Location }
        # Thư viện template dùng lại (meme, callout, bản đồ hành trình, thẻ cầu thủ...): templates\motion\README.md
        foreach ($sub in "compositions", "assets") {
            $src = Join-Path $Kit "templates\motion\$sub"
            if (Test-Path $src) { Copy-Item $src -Destination $motion -Recurse -Force }
        }
    }
    [ordered]@{ name = $Name; slug = $slug; motion = $motion; created = (Get-Date).ToString("s") } |
        ConvertTo-Json | Set-Content (Join-Path $proj ".vlogkit.json") -Encoding UTF8
    $claudeMd = Join-Path $proj "CLAUDE.md"
    if (-not (Test-Path $claudeMd)) {
        $t = Get-Content (Join-Path $Kit "templates\project\CLAUDE.md") -Raw -Encoding UTF8
        $t = $t.Replace("{{NAME}}", $Name).Replace("{{KIT}}", $Kit).Replace("{{MOTION}}", $motion).
                Replace("{{DEVICE}}", $cfg.device).Replace("{{GPU}}", $cfg.gpu).
                Replace("{{ENCODER}}", "$($cfg.encoder) $($cfg.encoderArgs)")
        [IO.File]::WriteAllText($claudeMd, $t, (New-Object Text.UTF8Encoding $false))
    }
    Write-Host "Đã tạo project '$Name' tại $proj"
    Write-Host "  1. Chép footage vào Videos\ và ảnh vào Pictures\"
    Write-Host "  2. cd `"$proj`"; vlog inventory; vlog transcribe Videos"
    Write-Host "  3. Mở Claude Code trong thư mục project và gõ /vlogkit:director"
}

function Invoke-Inventory([string]$Path) {
    $proj = if ($Path) { [IO.Path]::GetFullPath($Path) } else { Find-Project }
    if (-not $proj) { $proj = (Get-Location).Path }
    $lines = @("# Footage inventory", "", "_Tạo bởi ``vlog inventory`` lúc $(Get-Date -Format 'yyyy-MM-dd HH:mm')_", "",
               "| Clip | Codec | Độ phân giải | FPS | Bit depth | Transfer | Thời lượng | Audio |", "|---|---|---|---|---|---|---|---|")
    $total = 0.0
    $files = Get-ChildItem (Join-Path $proj "Videos") -Recurse -File | Where-Object { $_.Extension -match '^\.(mp4|mov|m4v|mkv|mts|avi)$' } | Sort-Object FullName
    foreach ($f in $files) {
        $j = ffprobe -v error -show_entries "stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt,color_transfer:format=duration" -of json $f.FullName | ConvertFrom-Json
        $v = $j.streams | Where-Object codec_type -eq "video" | Select-Object -First 1
        $a = $j.streams | Where-Object codec_type -eq "audio" | Select-Object -First 1
        $dur = [double]$j.format.duration; $total += $dur
        $fps = if ($v.r_frame_rate -match '(\d+)/(\d+)') { [math]::Round([double]$Matches[1] / [double]$Matches[2], 2) } else { "" }
        $bits = if ($v.pix_fmt -match '10') { "10-bit" } else { "8-bit" }
        $rel = $f.FullName.Substring($proj.Length + 1)
        $lines += "| $rel | $($v.codec_name) | $($v.width)×$($v.height) | $fps | $bits | $($v.color_transfer) | $([TimeSpan]::FromSeconds($dur).ToString('hh\:mm\:ss')) | $(if ($a) { $a.codec_name } else { '—' }) |"
    }
    $lines += "", "**Tổng: $($files.Count) clip, $([math]::Round($total / 60, 1)) phút.**"
    $out = Join-Path $proj "Edit\_footage.md"
    New-Item -ItemType Directory -Force (Split-Path $out) | Out-Null
    [IO.File]::WriteAllText($out, ($lines -join "`n"), (New-Object Text.UTF8Encoding $false))
    Write-Host "$($files.Count) clip, $([math]::Round($total / 60, 1)) phút -> $out"
}

function Invoke-MotionBatch($meta, [string]$proj, [string]$jobsFile, [bool]$force, $w) {
    # Mỗi job {comp, out, vars}: render compositions\<comp>.html với biến vars -> <project>\Motion\<out> (ProRes 4444 alpha, 4K)
    $jobs = Get-Content $jobsFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $tmp = Join-Path $env:TEMP "vlog-motion-vars.json"
    $utf8 = New-Object Text.UTF8Encoding $false
    $i = 0; $done = 0; $skipped = 0; $failed = @()
    foreach ($j in $jobs) {
        $i++
        $out = Join-Path $proj ("Motion\" + ($j.out -replace '/', '\'))
        if ((Test-Path $out) -and -not $force) { $skipped++; continue }
        New-Item -ItemType Directory -Force (Split-Path $out -Parent) | Out-Null
        $vars = if ($j.vars -and @($j.vars.PSObject.Properties).Count) { $j.vars | ConvertTo-Json -Depth 5 -Compress } else { "{}" }
        [IO.File]::WriteAllText($tmp, $vars, $utf8)
        Write-Host "[$i/$($jobs.Count)] $($j.comp) -> Motion\$($j.out)"
        hyperframes render -c "compositions/$($j.comp).html" -w $w --format mov --resolution landscape-4k --quiet --variables-file $tmp -o $out
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $out)) { $failed += $j.out } else { $done++ }
    }
    Write-Host "Xong: $done render, $skipped bỏ qua (đã có, dùng --force để làm lại), $($failed.Count) lỗi"
    if ($failed.Count) { $failed | ForEach-Object { Write-Host "  LỖI: $_" }; $global:LASTEXITCODE = 1 }
}

function Invoke-Motion([string]$Action = "preview", $More) {
    $proj = Find-Project; if (-not $proj) { throw "Không tìm thấy .vlogkit.json — hãy chạy lệnh trong thư mục project (hoặc vlog new trước)." }
    $meta = Get-Content (Join-Path $proj ".vlogkit.json") -Raw | ConvertFrom-Json
    $cfg = Get-Config; $w = if ($cfg) { $cfg.hyperframesWorkers } else { 1 }
    # Đường dẫn file jobs tính theo thư mục hiện tại, trước khi chuyển sang project HyperFrames
    $jobsArg = @($More) | Where-Object { $_ -and $_ -notlike "--*" } | Select-Object -First 1
    $jobsFile = if ($jobsArg) { [IO.Path]::GetFullPath([IO.Path]::Combine((Get-Location).Path, $jobsArg)) } else { Join-Path $proj "Edit\motion_jobs.json" }
    Push-Location $meta.motion
    try {
        if ($Action -eq "batch") {
            Invoke-MotionBatch $meta $proj $jobsFile (@($More) -contains "--force") $w
        } elseif ($Action -eq "render") {
            $out = Join-Path $proj ("Motion\" + $meta.slug + "_" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".mp4")
            hyperframes render -w $w -q delivery -o $out @More
        } else { hyperframes $Action @More }
    } finally { Pop-Location }
}

switch ($Command) {
    "doctor"     { Invoke-Doctor }
    "new"        { $n = $null; $p = $null; for ($i = 0; $i -lt $Rest.Count; $i++) { if ($Rest[$i] -in "-Name", "--name") { $n = $Rest[++$i] } else { $p = $Rest[$i] } }; Invoke-New $p $n }
    "inventory"  { Invoke-Inventory ($Rest | Select-Object -First 1) }
    "transcribe" { & (Join-Path $Kit "venvs\asr\Scripts\python.exe") -X utf8 (Join-Path $Kit "scripts\transcribe.py") @Rest }
    "sfx"        { & (Join-Path $Kit "venvs\sfx\Scripts\python.exe") -X utf8 (Join-Path $Kit "scripts\sfx.py") @Rest }
    "transcribe2" { & (Join-Path $Kit "venvs\whisper\Scripts\python.exe") -X utf8 (Join-Path $Kit "scripts\transcribe_whisper.py") @Rest }
    "subs"       { & (Join-Path $Kit "venvs\asr\Scripts\python.exe") -X utf8 (Join-Path $Kit "scripts\subs.py") @Rest }
    "beats"      { & (Join-Path $Kit "venvs\asr\Scripts\python.exe") -X utf8 (Join-Path $Kit "scripts\beats.py") @Rest }
    "review"     { & (Join-Path $Kit "venvs\asr\Scripts\python.exe") -X utf8 (Join-Path $Kit "scripts\review.py") @Rest }
    "render"     { & (Join-Path $Kit "venvs\asr\Scripts\python.exe") -X utf8 (Join-Path $Kit "scripts\render_edl.py") @Rest }
    "export"     { & (Join-Path $Kit "venvs\asr\Scripts\python.exe") -X utf8 (Join-Path $Kit "scripts\export_edl.py") @Rest }
    "motion"     { Invoke-Motion ($Rest | Select-Object -First 1) ($Rest | Select-Object -Skip 1) }
    "update"     { git -C $Kit pull; & (Join-Path $Kit "install.ps1") }
    default      { Get-Content $PSCommandPath -TotalCount 12 | Select-Object -Skip 1 | Write-Host }
}
exit $LASTEXITCODE
