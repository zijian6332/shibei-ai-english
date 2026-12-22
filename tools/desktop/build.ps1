# Run with Windows PowerShell or pwsh. The local SDK cache can also be supplied offline.
param([ValidatePattern('^[a-zA-Z0-9.-]+\.exe$')][string]$OutputName='Shibei.exe')
$ErrorActionPreference='Stop'
$version='1.0.4402.50'
$checksum='CE932A5FC2E49A050839434EEC3D31F8FF0B7CB8E2FFCC79CB541B256F4B1F2B'
$cache=Join-Path $PSScriptRoot 'packages'
$bin=Join-Path $PSScriptRoot 'bin'
New-Item -ItemType Directory -Path $cache,$bin -Force | Out-Null
$package=Join-Path $cache "Microsoft.Web.WebView2.$version.nupkg"
if(!(Test-Path -LiteralPath $package)) {
    [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
    $uri="https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$version/microsoft.web.webview2.$version.nupkg"
    Invoke-WebRequest -UseBasicParsing -Uri $uri -OutFile $package
}
if((Get-FileHash -LiteralPath $package -Algorithm SHA256).Hash -ne $checksum) { throw "Unexpected SDK checksum. Check $package." }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive=[IO.Compression.ZipFile]::OpenRead($package)
try {
    foreach($file in @('lib/net462/Microsoft.Web.WebView2.Core.dll','lib/net462/Microsoft.Web.WebView2.WinForms.dll',
                       'runtimes/win-x64/native/WebView2Loader.dll','LICENSE.txt','NOTICE.txt')){
        $entry=$archive.GetEntry($file)
        $name=$entry.Name
        if($name -like '*.txt') { $name='WebView2-'+$name }
        $dest=Join-Path $bin $name
        if((Test-Path -LiteralPath $dest) -and $name -like '*.dll'){
            $stream=$entry.Open()
            try{ $same=(Get-FileHash -Algorithm SHA256 -InputStream $stream).Hash -eq (Get-FileHash -LiteralPath $dest).Hash }
            finally { $stream.Dispose() }
            if($same){continue}
        }
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry,$dest,$true)
    }
} finally { $archive.Dispose() }
$csc=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$icon=Join-Path $PSScriptRoot '..\desk\static\shibei.ico'
& $csc /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 `
    "/out:$bin\$OutputName" "/win32icon:$icon" "/win32manifest:$PSScriptRoot\desktop.manifest" `
    /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Web.Extensions.dll /reference:System.Security.dll `
    "/reference:$bin\Microsoft.Web.WebView2.Core.dll" "/reference:$bin\Microsoft.Web.WebView2.WinForms.dll" `
    "$PSScriptRoot\Backend.cs" "$PSScriptRoot\Desktop.cs" "$PSScriptRoot\Window.cs" "$PSScriptRoot\Mini.cs"
if($LASTEXITCODE -ne 0){throw 'Desktop build failed.'}
Get-Item -LiteralPath "$bin\$OutputName" | Select-Object FullName,Length,LastWriteTime
