param([switch]$Clean)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = "$Root\.venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { throw "未找到虚拟环境：$Py" }

# 1. 确保 PyInstaller
& $Py -m pip show pyinstaller *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[构建] 安装 PyInstaller..."
    & $Py -m pip install pyinstaller -q --index-url https://pypi.tuna.tsinghua.edu.cn/simple
}

# 2. 清理旧产物
$Out = "$Root\dist\灵犀办公"
if ($Clean -and (Test-Path $Out)) {
    Remove-Item -LiteralPath $Out -Recurse -Force
}

# 3. 打包（onedir：保留源码式目录，稳定且好升级）
& $Py -m PyInstaller --noconfirm --clean --onedir --console --name "灵犀办公" `
    --add-data "web;web" `
    --add-data "templates;templates" `
    --add-data "server/prompts;server/prompts" `
    --collect-all fastapi `
    --collect-all uvicorn `
    --collect-all pydantic `
    --hidden-import multipart `
    --hidden-import httpx `
    --hidden-import pypdf `
    app_launcher.py

if ($LASTEXITCODE -ne 0) { throw "PyInstaller 打包失败" }

# 4. 把 OfficeCLI 二进制放进应用目录（不进 _internal，方便单独升级）
New-Item -ItemType Directory -Force -Path "$Out\bin\officecli" | Out-Null
Copy-Item "$Root\bin\officecli\officecli.exe" "$Out\bin\officecli\officecli.exe" -Force
Copy-Item "$Root\.env.example" "$Out\.env.example" -Force
Copy-Item "$Root\独立版说明.txt" "$Out\独立版说明.txt" -Force
Copy-Item "$Root\README.md" "$Out\README.md" -Force

Write-Host ""
Write-Host "[构建] 完成：$Out"
Write-Host "[构建] 双击「灵犀办公.exe」即可运行（目标机器无需安装 Python/Office）"
