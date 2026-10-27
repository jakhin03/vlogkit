<#
.SYNOPSIS
  VlogKit installer: cài toàn bộ pipeline dựng vlog (7 role) lên một máy Windows mới.

.DESCRIPTION
  Chạy lại bao nhiêu lần cũng được (idempotent): bước nào đã xong thì bỏ qua.
    1. Phần mềm nền (winget): Python 3.11, Node.js LTS, FFmpeg, Git
    2. venvs\asr  : Parakeet tiếng Việt (NeMo) + KenLM (wheel build sẵn, không cần VS Build Tools)
       venvs\whisper: faster-whisper + PhoWhisper-large (transcript chính xác hơn, dùng cho phụ đề)
    3. venvs\sfx  : AudioLDM2 / Stable Audio (diffusers)
    4. models\    : Parakeet .nemo + LM 4-gram (tải từ Hugging Face, hoặc copy từ -ModelsFrom)
    5. HyperFrames CLI + headless Chrome
    6. Plugin Claude Code: hyperframes + vlogkit
    7. Thêm bin\ vào PATH, chạy `vlog doctor` để nhận diện GPU / encoder

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File install.ps1
  powershell -ExecutionPolicy Bypass -File install.ps1 -ModelsFrom D:\VlogKit-models -Torch cpu
#>
param(
    [ValidateSet("auto", "cpu", "cuda")] [string]$Torch = "auto",
    [string]$ModelsFrom = "",   # thư mục chứa sẵn model (USB/ổ mạng) để khỏi tải lại
    [switch]$SkipSfx,           # bỏ qua Sound designer (tiết kiệm ~5 GB)
    [switch]$SkipModels,        # không tải model lúc cài (tải khi dùng lần đầu)
    [switch]$SkipPlugins        # không đăng ký plugin Claude Code
)
$ErrorActionPreference = "Stop"
$Kit = $PSScriptRoot

# ---- Phiên bản đã kiểm chứng chạy ổn cùng nhau -------------------------------------------
$PY_VERSION       = "3.11"
$TORCH_CPU        = "torch==2.14.1 torchaudio==2.11.0"
$TORCH_CUDA_INDEX = "https://download.pytorch.org/whl/cu128"
$HYPERFRAMES      = "0.8.200"
$PARAKEET_REPO    = "nvidia/parakeet-ctc-0.6b-Vietnamese"
$PARAKEET_FILES   = @(
    "parakeet-ctc-0.6b-vi.nemo",
    "lm_4gram_wiki_traintext_4x_vi_en_dict_newStyleTone_PnC_vi_en_2.0.bin",
    "lm_4gram_wiki_traintext_4x_vi_en_dict_newStyleTone_PnC_vi_en_2.0_filtered.lexicon",
    "README.md"
)
# -------------------------------------------------------------------------------------------

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Ok($msg)   { Write-Host "    OK  $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "    !!  $msg" -ForegroundColor Yellow }
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}
function Has($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function Invoke-Native {
    # Chạy lệnh ngoài, dừng cài đặt nếu lỗi
    param([string]$Exe, [string[]]$Arguments)
    # PS 5.1 biến stderr của chương trình ngoài (progress bar, warning) thành lỗi khi bị redirect: chỉ tin exit code
    $ErrorActionPreference = "Continue"
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Lệnh thất bại ($LASTEXITCODE): $Exe $($Arguments -join ' ')" }
}

# NeMo/ffmpeg dễ lỗi với đường dẫn có dấu hoặc khoảng trắng
if ($Kit -match '[^\x21-\x7E\\:]') {
    throw "VlogKit đang ở '$Kit'. Hãy đặt ở đường dẫn không dấu, không khoảng trắng (vd. C:\VlogKit) rồi chạy lại."
}

# ---- 1. Phần mềm nền ----------------------------------------------------------------------
Step "Phần mềm nền (winget) — nếu Windows hỏi quyền Administrator (UAC), hãy bấm Yes"
Refresh-Path
$apps = @(
    @{ Id = "Python.Python.$PY_VERSION"; Test = { & py "-$PY_VERSION" -c "1" 2>$null; $LASTEXITCODE -eq 0 } },
    @{ Id = "OpenJS.NodeJS.LTS";         Test = { (Has node) -and ([int]((node --version) -replace '^v(\d+).*', '$1') -ge 22) } },
    @{ Id = "Gyan.FFmpeg";               Test = { Has ffmpeg } },
    @{ Id = "Git.Git";                   Test = { Has git } },
    # Subtitle Edit: duyệt/sửa phụ đề cùng video (không bắt buộc)
    @{ Id = "Nikse.SubtitleEdit";        Optional = $true; Test = { (Test-Path "$env:ProgramFiles\Subtitle Edit") -or (Test-Path "${env:ProgramFiles(x86)}\Subtitle Edit") -or (Test-Path "$env:LOCALAPPDATA\Programs\Subtitle Edit") } }
)
foreach ($a in $apps) {
    if (& $a.Test) { Ok $a.Id; continue }
    winget install --id $a.Id -e --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
    Refresh-Path
    if (& $a.Test) { Ok "$($a.Id) (vừa cài)" }
    elseif ($a.Optional) { Warn "$($a.Id) chưa cài được (không bắt buộc) — có thể cài tay sau." }
    else { throw "Cài $($a.Id) chưa thành công. Mở terminal mới rồi chạy lại install.ps1." }
}
$Python = (& py "-$PY_VERSION" -c "import sys; print(sys.executable)").Trim()

# ---- GPU ----------------------------------------------------------------------------------
if ($Torch -eq "auto") { $Torch = if (Has nvidia-smi) { "cuda" } else { "cpu" } }
Ok "PyTorch: $Torch"

function New-Venv($name, $requirements, [scriptblock]$extra) {
    $venv = Join-Path $Kit "venvs\$name"
    $py = Join-Path $venv "Scripts\python.exe"
    $stamp = Join-Path $venv ".vlogkit-installed"
    $want = "$Torch|" + (Get-FileHash (Join-Path $Kit "requirements\$requirements")).Hash
    if ((Test-Path $stamp) -and ((Get-Content $stamp -Raw).Trim() -eq $want)) { Ok "venvs\$name đã cài"; return }
    if (-not (Test-Path $py)) { Invoke-Native $Python @("-m", "venv", $venv) }
    Invoke-Native $py @("-m", "pip", "install", "-q", "--upgrade", "pip")
    if ($Torch -eq "cuda") {
        Invoke-Native $py (@("-m", "pip", "install", "-q", "torch", "torchaudio", "--index-url", $TORCH_CUDA_INDEX))
    } else {
        Invoke-Native $py (@("-m", "pip", "install", "-q") + $TORCH_CPU.Split(" ") + @("--index-url", "https://download.pytorch.org/whl/cpu"))
    }
    Invoke-Native $py @("-m", "pip", "install", "-q", "-r", (Join-Path $Kit "requirements\$requirements"))
    if ($extra) { & $extra $py }
    Set-Content -Path $stamp -Value $want
    Ok "venvs\$name"
}

# ---- 2. Transcriber -----------------------------------------------------------------------
Step "Transcriber: Parakeet tiếng Việt + KenLM (venvs\asr)"
New-Venv "asr" "asr.txt" {
    param($py)
    $wheel = Get-ChildItem (Join-Path $Kit "wheels") -Filter "kenlm-*-cp311-*win_amd64.whl" | Select-Object -First 1
    Invoke-Native $py @("-m", "pip", "install", "-q", $wheel.FullName)
    # pyctcdecode ghim numpy<2 nhưng chạy tốt với numpy 2 => cài không kéo dependency
    Invoke-Native $py @("-m", "pip", "install", "-q", "--no-deps", "pyctcdecode==0.5.0")
}

# ---- 2b. Transcriber v2 (Whisper tiếng Việt) -------------------------------------------------
Step "Transcriber v2: faster-whisper + PhoWhisper (venvs\whisper)"
$wv = Join-Path $Kit "venvs\whisper"
$wpy = Join-Path $wv "Scripts\python.exe"
$wstamp = Join-Path $wv ".vlogkit-installed"
$wwant = (Get-FileHash (Join-Path $Kit "requirements\whisper.txt")).Hash
if ((Test-Path $wstamp) -and ((Get-Content $wstamp -Raw).Trim() -eq $wwant)) { Ok "venvs\whisper đã cài" } else {
    if (-not (Test-Path $wpy)) { Invoke-Native $Python @("-m", "venv", $wv) }
    Invoke-Native $wpy @("-m", "pip", "install", "-q", "--upgrade", "pip")
    Invoke-Native $wpy @("-m", "pip", "install", "-q", "-r", (Join-Path $Kit "requirements\whisper.txt"))
    Set-Content -Path $wstamp -Value $wwant
    Ok "venvs\whisper"
}

# ---- 3. Sound designer --------------------------------------------------------------------
if (-not $SkipSfx) {
    Step "Sound designer: AudioLDM2 / Stable Audio (venvs\sfx)"
    New-Venv "sfx" "sfx.txt" $null
}

# ---- 4. Models ----------------------------------------------------------------------------
$Models = Join-Path $Kit "models"
New-Item -ItemType Directory -Force $Models | Out-Null
if ($ModelsFrom) {
    Step "Copy model từ $ModelsFrom"
    foreach ($f in $PARAKEET_FILES) {
        $src = Join-Path $ModelsFrom $f
        if ((Test-Path $src) -and -not (Test-Path (Join-Path $Models $f))) { Copy-Item $src $Models; Ok $f }
    }
}
if (-not $SkipModels) {
    Step "Tải model Parakeet + LM (~2.6 GB, bỏ qua file đã có)"
    $asrPy = Join-Path $Kit "venvs\asr\Scripts\python.exe"
    foreach ($f in $PARAKEET_FILES) {
        if (Test-Path (Join-Path $Models $f)) { Ok $f; continue }
        Invoke-Native $asrPy @("-c", "from huggingface_hub import hf_hub_download as d; d('$PARAKEET_REPO', '$f', local_dir=r'$Models')")
        Ok "$f (vừa tải)"
    }
    Step "Tải PhoWhisper-large CT2 (~3.1 GB) cho Transcriber v2"
    $pho = Join-Path $Models "phowhisper-large-ct2"
    if (Test-Path (Join-Path $pho "model.bin")) { Ok "phowhisper-large-ct2" } else {
        if ($ModelsFrom -and (Test-Path (Join-Path $ModelsFrom "phowhisper-large-ct2\model.bin"))) {
            Copy-Item -Recurse (Join-Path $ModelsFrom "phowhisper-large-ct2") $Models
        } else {
            Invoke-Native $asrPy @("-c", "from huggingface_hub import snapshot_download as s; s('thoaibuiic/PhoWhisper-large-ct2', local_dir=r'$pho')")
        }
        Ok "phowhisper-large-ct2 (vừa tải)"
    }
    if (-not $SkipSfx) {
        Step "Tải sẵn AudioLDM2 vào cache Hugging Face (~3 GB)"
        $sfxPy = Join-Path $Kit "venvs\sfx\Scripts\python.exe"
        # DiffusionPipeline.download chỉ tải đúng file pipeline cần (snapshot_download kéo cả bản trùng .bin)
        Invoke-Native $sfxPy @("-c", "from diffusers import DiffusionPipeline as P; P.download('cvssp/audioldm2')")
        Ok "cvssp/audioldm2"
    }
}

# ---- 5. HyperFrames -----------------------------------------------------------------------
Step "Animator: HyperFrames $HYPERFRAMES"
$hfVer = if (Has hyperframes) { (hyperframes --version 2>$null | Select-Object -First 1) } else { "" }
if ("$hfVer".Trim() -ne $HYPERFRAMES) {
    Invoke-Native "npm.cmd" @("install", "-g", "hyperframes@$HYPERFRAMES", "--allow-scripts=esbuild")
    Refresh-Path
}
Ok "hyperframes $(hyperframes --version 2>$null | Select-Object -First 1)"
Invoke-Native "hyperframes.cmd" @("browser", "ensure")

# ---- 6. Plugin Claude Code ----------------------------------------------------------------
if (-not $SkipPlugins) {
    Step "Plugin Claude Code"
    if (Has claude) {
        $installed = (claude plugin list 2>$null) -join "`n"
        if ($installed -notmatch "hyperframes@hyperframes") {
            claude plugin marketplace add https://github.com/heygen-com/hyperframes.git
            claude plugin install hyperframes@hyperframes
        }
        if ($installed -notmatch "vlogkit@vlogkit") {
            claude plugin marketplace add $Kit
            claude plugin install vlogkit@vlogkit
        } else {
            claude plugin marketplace update vlogkit
        }
        Ok "hyperframes@hyperframes, vlogkit@vlogkit"
    } else {
        Warn "Chưa có Claude Code. Cài tại https://claude.com/claude-code rồi chạy lại install.ps1 (hoặc: install.ps1 -SkipPlugins)."
    }
}

# ---- 7. PATH + doctor ---------------------------------------------------------------------
Step "Thêm VlogKit vào PATH"
$bin = Join-Path $Kit "bin"
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if (($userPath -split ";") -notcontains $bin) {
    [Environment]::SetEnvironmentVariable("Path", "$userPath;$bin", "User")
    Ok "Đã thêm $bin (mở terminal mới để dùng lệnh 'vlog')"
} else { Ok $bin }
[Environment]::SetEnvironmentVariable("VLOGKIT_HOME", $Kit, "User")
Refresh-Path

& (Join-Path $bin "vlog.ps1") doctor
Write-Host "`nXong. Mở terminal MỚI rồi tạo project:  vlog new `"D:\Vlog\Ten du an`"" -ForegroundColor Green
