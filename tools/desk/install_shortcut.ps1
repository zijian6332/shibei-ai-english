$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$icon=Join-Path $PSScriptRoot 'static\shibei.ico'
$shell=New-Object -ComObject WScript.Shell
foreach($folder in @($root,[Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs'))){
    $path=Join-Path $folder '拾贝 · AI 英语.lnk'
    $link=$shell.CreateShortcut($path)
    $link.TargetPath=Join-Path $root 'tools\.venv\Scripts\pythonw.exe'
    $link.Arguments='"'+(Join-Path $PSScriptRoot 'server.py')+'"'
    $link.WorkingDirectory=$root
    $link.IconLocation=$icon+',0'
    $link.Description='英语听力、AI 前沿与论文精读'
    $link.Save()
    Get-Item -LiteralPath $path | Select-Object FullName
}
