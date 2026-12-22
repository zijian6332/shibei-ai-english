# Windows PowerShell/pwsh. Only the files installed by wheel manifests are copied.
param(
    [string] $VocabData = 'D:\personal_project\doing\vocab-app\vocab-app\data'
)
$ErrorActionPreference = 'Stop'
$base = [System.IO.Path]::GetFullPath($PSScriptRoot)
$bin = Join-Path $base 'bin'
$cache = Join-Path $base 'packages'
$python = Join-Path $base '..\.venv\Scripts\python.exe'
$batch = [Guid]::NewGuid().ToString('N')
New-Item -ItemType Directory -Path $bin,$cache -Force | Out-Null
foreach($folder in @($base,$bin,$cache)) {
    if((Get-Item -LiteralPath $folder).Attributes -band [IO.FileAttributes]::ReparsePoint){throw "Unexpected junction: $folder"}
}
$runtime = Join-Path $cache "runtime-$batch"
$data = Join-Path $cache "data-$batch"
& $python -B -I "$base\stage-runtime.py" $runtime $VocabData
if($LASTEXITCODE -ne 0){throw 'Staging failed.'}
& "$runtime\python.exe" -I -B "$base\verify-runtime.py" $data
if($LASTEXITCODE -ne 0){throw "Runtime verification failed: $runtime"}
# Keep earlier builds recoverable. Move only known directories inside this project's output.
foreach($kind in @('data','runtime')){
    $dest = Join-Path $bin $kind
    $stage = Join-Path $cache "$kind-$batch"
    if((Resolve-Path -LiteralPath $stage).ProviderPath -ne $stage -or
        ((Get-Item -LiteralPath $stage).Attributes -band [IO.FileAttributes]::ReparsePoint)){
        throw "Unexpected staging directory: $stage"
    }
    if(Test-Path -LiteralPath $dest) {
        if((Resolve-Path -LiteralPath $dest).ProviderPath -ne $dest -or
            ((Get-Item -LiteralPath $dest).Attributes -band [IO.FileAttributes]::ReparsePoint)){
            throw "Unexpected destination: $dest"
        }
        $backup=Join-Path $cache "previous-$kind-$batch"
        Move-Item -LiteralPath $dest -Destination $backup
    }
    Move-Item -LiteralPath $stage -Destination $dest
}
& "$bin\runtime\python.exe" -I -B "$base\verify-runtime.py" "$bin\data"
if($LASTEXITCODE -ne 0){throw 'Final runtime validation failed.'}
