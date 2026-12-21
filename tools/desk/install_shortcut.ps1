$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$icon=Join-Path $PSScriptRoot 'static\shiting.ico'
Add-Type -AssemblyName System.Drawing
$bitmap=New-Object System.Drawing.Bitmap 64,64
$g=[System.Drawing.Graphics]::FromImage($bitmap)
$g.SmoothingMode='AntiAlias'
$blue=[System.Drawing.SolidBrush]::new([System.Drawing.ColorTranslator]::FromHtml('#2e56d5'))
$g.FillRectangle($blue,0,15,64,34)
$g.FillRectangle($blue,15,0,34,64)
foreach ($x in @(0,34)){
    foreach ($y in @(0,34)){$g.FillEllipse($blue,$x,$y,30,30)}
}
$pen=[System.Drawing.Pen]::new([System.Drawing.Color]::White,5)
$pen.StartCap='Round'
$pen.EndCap='Round'
$i=12
foreach($len in @(4,13,21,11,4)){$g.DrawLine($pen,$i,(32-$len),$i,(32+$len))
    $i+=10
}
$f=[System.IO.File]::Create($icon)
try{[System.Drawing.Icon]::FromHandle($bitmap.GetHicon()).Save($f)}finally{$f.Close()
$g.Dispose()
$bitmap.Dispose()}
$shell=New-Object -ComObject WScript.Shell
foreach($folder in @($root,[Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs'))){
    $path=Join-Path $folder '拾听 · AI 英语.lnk'
    $link=$shell.CreateShortcut($path)
    $link.TargetPath=Join-Path $root 'tools\.venv\Scripts\pythonw.exe'
    $link.Arguments='"'+(Join-Path $PSScriptRoot 'server.py')+'"'
    $link.WorkingDirectory=$root
    $link.IconLocation=$icon+',0'
    $link.Description='本地听力、AI 前沿与学习合集'
    $link.Save()
    Get-Item -LiteralPath $path | Select-Object FullName
}
