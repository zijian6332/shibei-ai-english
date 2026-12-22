$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$icon=Join-Path $PSScriptRoot 'static\shibei.ico'
$exe=Join-Path $root 'tools\desktop\bin\Shibei.exe'
if(-not (Test-Path -LiteralPath $exe)){ throw '请先构建拾贝桌面程序。' }
$shell=New-Object -ComObject WScript.Shell
foreach($folder in @($root,[Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs'))){
    $path=Join-Path $folder '拾贝 · AI 英语.lnk'
    $link=$shell.CreateShortcut($path)
    $link.TargetPath=$exe
    $link.Arguments=''
    $link.WorkingDirectory=$root
    $link.IconLocation=$icon+',0'
    $link.Description='拾贝 0.3.0 · 影音、阅读、论文与词句复习'
    $link.Save()
    Get-Item -LiteralPath $path | Select-Object FullName
}
