param(
    [string]$BinDir = (Join-Path (Split-Path -Parent $PSScriptRoot) "bin\officecli"),
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$Asset = "officecli-win-x64.exe"
$Target = Join-Path $BinDir "officecli.exe"

if ((Test-Path $Target) -and -not $Force) {
    Write-Host "[officecli] 已存在：$Target"
    exit 0
}

New-Item -ItemType Directory -Force -Path $BinDir | Out-Null

$Urls = @(
    "https://d.officecli.ai/releases/latest/download/$Asset",
    "https://gh-proxy.com/https://github.com/iOfficeAI/OfficeCLI/releases/latest/download/$Asset",
    "https://github.com/iOfficeAI/OfficeCLI/releases/latest/download/$Asset"
)

foreach ($Url in $Urls) {
    Write-Host "[officecli] 尝试下载：$Url"
    curl.exe -L --fail --retry 2 -o $Target $Url
    if ($LASTEXITCODE -eq 0 -and (Test-Path $Target) -and (Get-Item $Target).Length -gt 10MB) {
        Write-Host "[officecli] 下载成功：$((Get-Item $Target).Length / 1MB) MB"
        exit 0
    }
    Remove-Item $Target -Force -ErrorAction SilentlyContinue
}

throw "[officecli] 所有下载源都失败了，请手动从 https://github.com/iOfficeAI/OfficeCLI/releases 下载 officecli-win-x64.exe"
