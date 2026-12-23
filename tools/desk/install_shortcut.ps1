$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$artwork=Join-Path $PSScriptRoot 'static\shibei.ico'
$exe=Join-Path $root 'tools\desktop\bin\Shibei.exe'
if(-not (Test-Path -LiteralPath $exe)){ throw '请先构建拾贝桌面程序。' }
# Use a content-specific pathname so revised artwork gets a fresh icon-cache entry.
$fingerprint=(Get-FileHash -LiteralPath $artwork -Algorithm SHA256).Hash.Substring(0,12)
$icon=Join-Path (Split-Path -Parent $exe) ('Shibei-icon-'+$fingerprint+'.ico')
if(-not (Test-Path -LiteralPath $icon)){ Copy-Item -LiteralPath $artwork -Destination $icon }
if(-not ('ShibeiShellRefresh' -as [type])){
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class ShibeiShellRefresh {
    [DllImport("shell32.dll", CharSet=CharSet.Unicode)]
    public static extern void SHChangeNotify(uint eventId, uint flags, string path, IntPtr unused);
}
'@
}
function Update-ShibeiShellItem([string]$path){
    [ShibeiShellRefresh]::SHChangeNotify(0x00002000,0x0005,$path,[IntPtr]::Zero)
}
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
    Update-ShibeiShellItem $path
    Get-Item -LiteralPath $path | Select-Object FullName
    $quick=Join-Path $folder '拾贝 · 背单词.lnk'
    $link=$shell.CreateShortcut($quick)
    $link.TargetPath=$exe
    $link.Arguments='--mini'
    $link.WorkingDirectory=$root
    $link.IconLocation=$icon+',0'
    $link.Description='直接打开刷词小窗，贴边后移开收起、触碰展开'
    $link.Save()
    Update-ShibeiShellItem $quick
    Get-Item -LiteralPath $quick | Select-Object FullName
}
# Update existing pins belonging to this exact installation and preserve their arguments.
$pinned=Join-Path ([Environment]::GetFolderPath('ApplicationData')) 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'
if(Test-Path -LiteralPath $pinned){
    Get-ChildItem -LiteralPath $pinned -Filter '*.lnk' -File | ForEach-Object {
        $entry=$shell.CreateShortcut($_.FullName)
        if($entry.TargetPath -eq $exe){
            $entry.IconLocation=$icon+',0'
            $entry.Save()
            Update-ShibeiShellItem $_.FullName
            $_ | Select-Object FullName
        }
    }
}
Update-ShibeiShellItem $exe
