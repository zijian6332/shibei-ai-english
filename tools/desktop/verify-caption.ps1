param([string]$Executable='Shibei.exe',[string]$Screenshot)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$assembly=[Reflection.Assembly]::LoadFrom((Join-Path $PSScriptRoot "bin/$Executable"))
$type=$assembly.GetType('Shibei.SidebarCaptionButton')
$flags=[Reflection.BindingFlags]'Instance,Public,NonPublic'
$constructor=$type.GetConstructor($flags,$null,[type[]]@([bool]),$null)
$hintField=$type.GetField('hint',$flags)
$mouseEnter=$type.GetMethod('OnMouseEnter',$flags)
$mouseLeave=$type.GetMethod('OnMouseLeave',$flags)

# Exercise the real WinForms controls on a transparent test-only window.
# The user's cursor and the running application are untouched.
$owner=New-Object System.Windows.Forms.Form
$owner.Opacity=0
$owner.ShowInTaskbar=$false
$button=$constructor.Invoke(@($true))
$button.Size=New-Object Drawing.Size(60,56)
$bitmap=New-Object Drawing.Bitmap($button.Width,$button.Height)
$owner.Show()
$button.Show($owner)
try {
    $mouseEnter.Invoke($button,@([EventArgs]::Empty))
    if($null -ne $hintField.GetValue($button)){throw 'The hint should be delayed.'}
    $deadline=(Get-Date).AddSeconds(2)
    do {
        [Windows.Forms.Application]::DoEvents()
        Start-Sleep -Milliseconds 20
        $hint=$hintField.GetValue($button)
    } until($null -ne $hint -or (Get-Date) -gt $deadline)
    if($null -eq $hint -or !$hint.Visible -or $hint.Owner -ne $button) {
        throw 'The hover hint did not appear as an owned window.'
    }
    if($hint.Text -ne '展开/收起侧栏 · Ctrl+Shift+S'){throw 'Unexpected tooltip text.'}
    $button.DrawToBitmap($bitmap,$button.ClientRectangle)
    if($bitmap.GetPixel(1,1).ToArgb() -ne $button.BackColor.ToArgb() -or
       $bitmap.GetPixel(30,7).ToArgb() -eq $button.BackColor.ToArgb()){
        throw 'The hover background should be round with clear corners.'
    }
    if($Screenshot){
        $image=New-Object Drawing.Bitmap($hint.Width,$hint.Height)
        try {
            $hint.DrawToBitmap($image,$hint.ClientRectangle)
            $image.Save($Screenshot,[Drawing.Imaging.ImageFormat]::Png)
        } finally {$image.Dispose()}
    }
    $mouseLeave.Invoke($button,@([EventArgs]::Empty))
    if($null -ne $hintField.GetValue($button)){throw 'The hint remained after mouse leave.'}
    Write-Output 'PASS native round hover, delayed shortcut hint and dismissal'
} finally {
    $bitmap.Dispose()
    $button.Dispose()
    $owner.Dispose()
}
