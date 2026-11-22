# Proje kökünde kullanım örnekleri:
# .\run.ps1 experiments/week2_test.py --password "Test-Parola-123"
# .\run.ps1 experiments/week2_test.py --password "Test-Parola-123" -Log
# .\run.ps1 experiments/week2_test.py | Select-String "image_35", "TEST 2"
# -Log çalıştırıcıya aittir; diğer argümanlar değiştirilmeden Python'a aktarılır.

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = "1"

# Parametre bağlayıcısı kullanmadan Python seçeneklerini olduğu gibi korur.
$logEnabled = $false
$pythonArguments = @()
foreach ($argument in $args) {
    if ($argument -eq '-Log') {
        $logEnabled = $true
    } else {
        $pythonArguments += $argument
    }
}
if ($pythonArguments.Count -eq 0) {
    Write-Error 'Kullanım: .\run.ps1 <script.py> [argümanlar...] [-Log]'
    exit 1
}

$pythonPath = $null
foreach ($environmentName in @('.venv', 'venv')) {
    $candidatePath = Join-Path $PSScriptRoot "$environmentName\Scripts\python.exe"
    if (Test-Path -LiteralPath $candidatePath -PathType Leaf) {
        $pythonPath = $candidatePath
        break
    }
}
if ($null -eq $pythonPath) {
    Write-Error 'Projenin .venv veya venv klasöründe Python bulunamadı. Önce proje kökünde python -m venv .venv komutunu çalıştırın.'
    exit 1
}

$writer = $null
$previousPythonUnbuffered = $env:PYTHONUNBUFFERED
try {
    $env:PYTHONUNBUFFERED = "1"
    if ($logEnabled) {
        $logDirectory = Join-Path $PSScriptRoot 'output\logs'
        [System.IO.Directory]::CreateDirectory($logDirectory) | Out-Null
        $scriptName = [System.IO.Path]::GetFileNameWithoutExtension($pythonArguments[0])
        $timestamp = Get-Date -Format 'yyyyMMdd_HHmmss'
        $logPath = Join-Path $logDirectory "${scriptName}_${timestamp}.log"
        # Windows PowerShell 5.1 dahil her sürümde UTF-8 günlük yazar.
        $writer = [System.IO.StreamWriter]::new($logPath, $false, [System.Text.UTF8Encoding]::new($false))
        $writer.AutoFlush = $true
        & $pythonPath @pythonArguments 2>&1 | ForEach-Object {
            $writer.WriteLine([string]$_)
            Write-Output $_
        }
        $pythonExitCode = $LASTEXITCODE
    } else {
        & $pythonPath @pythonArguments
        $pythonExitCode = $LASTEXITCODE
    }
} finally {
    $env:PYTHONUNBUFFERED = $previousPythonUnbuffered
    if ($null -ne $writer) {
        $writer.Dispose()
    }
}
exit $pythonExitCode
