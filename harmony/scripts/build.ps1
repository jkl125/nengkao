# Rebuild the HAP without opening DevEco Studio.
param()
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$candidates = @('D:\Program Files\Huawei\DevEco Studio', 'C:\Huawei\DevEco Studio')
$dev = $candidates | Where-Object { Test-Path (Join-Path $_ 'tools\hvigor\bin\hvigorw.bat') } | Select-Object -First 1
if (-not $dev) { throw 'DevEco Studio not found (looked for D:\Program Files\Huawei\DevEco Studio and C:\Huawei\DevEco Studio).' }
$env:DEVECO_SDK_HOME = Join-Path $dev 'sdk'
$env:JAVA_HOME = Join-Path $dev 'jbr'
$env:PATH = (Join-Path $dev 'jbr\bin') + ';' + (Join-Path $dev 'tools\node') + ';' + $env:PATH
Push-Location $project
try {
  & (Join-Path $dev 'tools\hvigor\bin\hvigorw.bat') --mode module -p module=entry@default -p product=default -p buildMode=debug assembleHap --no-daemon
} finally {
  Pop-Location
}
Get-ChildItem (Join-Path $project 'entry\build\default\outputs\default') -Filter *.hap |
  Select-Object Name, Length, LastWriteTime
