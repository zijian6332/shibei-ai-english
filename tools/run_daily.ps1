$root = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $PSScriptRoot 'desktop\bin\runtime\python.exe'
if (-not (Test-Path -LiteralPath $runtime)) { $runtime = Join-Path $PSScriptRoot '.venv\Scripts\python.exe' }
$env:PYTHONUTF8 = '1'
$day = Get-Date -Format 'yyyy-MM-dd'
$log = Join-Path $root "logs\daily-$day.log"
$utf8 = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = $utf8
$OutputEncoding = $utf8
$env:PYTHONIOENCODING = 'utf-8'
# Read the current user-scoped key when a scheduled process does not inherit it.
if (-not $env:DEEPSEEK_API_KEY) { $env:DEEPSEEK_API_KEY = [Environment]::GetEnvironmentVariable('DEEPSEEK_API_KEY','User') }
& $runtime -u "$PSScriptRoot\desk\library.py" 2>&1 | ForEach-Object {
    [IO.File]::AppendAllText($log, $_.ToString() + [Environment]::NewLine, $utf8)
}
$libraryExit = $LASTEXITCODE
& $runtime -u "$PSScriptRoot\desk\listening.py" 2>&1 | ForEach-Object {
    [IO.File]::AppendAllText($log, $_.ToString() + [Environment]::NewLine, $utf8)
}
$listenExit = $LASTEXITCODE
& $runtime -u "$PSScriptRoot\desk\offline.py" 2>&1 | ForEach-Object {
    [IO.File]::AppendAllText($log, $_.ToString() + [Environment]::NewLine, $utf8)
}
$offlineExit = $LASTEXITCODE
& $runtime -u "$PSScriptRoot\daily_update.py" @args 2>&1 | ForEach-Object {
    $line = $_.ToString()
    Write-Output $line
    [IO.File]::AppendAllText($log, $line + [Environment]::NewLine, $utf8)
}
$digestExit = $LASTEXITCODE
if ($listenExit -ne 0) { exit $listenExit }
if ($digestExit -ne 0) { exit $digestExit }
if ($libraryExit -ne 0) { exit $libraryExit }
exit $offlineExit
