param(
    [switch]$FrameworkDependent
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$dotnet = Join-Path $root "..\.toolchain\dotnet8\dotnet.exe"
if (-not (Test-Path $dotnet)) { $dotnet = "dotnet" }

$tmp = Join-Path $root "..\.tmp"
$env:TEMP = Join-Path $tmp "jtmp"
$env:TMP = $env:TEMP
$env:DOTNET_CLI_HOME = Join-Path $tmp "dotnet-home"
$env:NUGET_PACKAGES = Join-Path $tmp "nuget"
$env:NUGET_HTTP_CACHE_PATH = Join-Path $tmp "nuget-http"
New-Item -ItemType Directory -Force -Path $env:TEMP, $env:DOTNET_CLI_HOME | Out-Null

$name = if ($FrameworkDependent) { "win-x64-fd" } else { "win-x64" }
$out = Join-Path $root "dist\$name"
$selfContained = if ($FrameworkDependent) { "false" } else { "true" }

& $dotnet publish (Join-Path $root "FengxiangMusic.Pc\FengxiangMusic.Pc.csproj") `
    -c Release -r win-x64 --self-contained $selfContained `
    -o $out
if ($LASTEXITCODE -ne 0) { throw "dotnet publish 失败，退出码 $LASTEXITCODE" }

$zip = Join-Path $root "dist\FengxiangMusic-PC-$name.zip"
if (Test-Path $zip) { Remove-Item -Recurse -Force $zip }
Compress-Archive -Path (Join-Path $out "*") -DestinationPath $zip -CompressionLevel Optimal
Write-Host "发布完成：$out"
Write-Host "压缩包：$zip"
