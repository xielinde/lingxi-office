param([switch]$Background)

# 灵犀办公 · 一键启动（加 -Background 后台启动，日志写 server.out.log / server.err.log）
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

# 0. 确保 OfficeCLI 二进制存在（不入库，自动下载）
if (-not (Test-Path "$Root\bin\officecli\officecli.exe")) {
    Write-Host "[灵犀办公] 未找到 OfficeCLI，正在下载..."
    & "$Root\scripts\fetch-officecli.ps1"
}

# 1. 准备虚拟环境
if (-not (Test-Path "$Root\.venv\Scripts\python.exe")) {
    Write-Host "[灵犀办公] 首次运行，正在创建 Python 虚拟环境..."
    python -m venv "$Root\.venv"
    if ($LASTEXITCODE -ne 0) { throw "创建虚拟环境失败" }
}

# 2. 安装依赖（使用国内镜像加速）
$Py = "$Root\.venv\Scripts\python.exe"
$PipCheck = & $Py -c "import fastapi, uvicorn, httpx, dotenv; print('ok')" 2>$null
if ($PipCheck -ne "ok") {
    Write-Host "[灵犀办公] 安装依赖..."
    & $Py -m pip install --upgrade pip -q
    & $Py -m pip install -r "$Root\server\requirements.txt" -q `
        --index-url https://pypi.tuna.tsinghua.edu.cn/simple
    if ($LASTEXITCODE -ne 0) { throw "依赖安装失败，请检查网络" }
}

# 3. 生成 .env（不存在时）
if (-not (Test-Path "$Root\.env")) {
    Copy-Item "$Root\.env.example" "$Root\.env"
    $Env = Get-Content "$Root\.env" -Raw
    $Filled = $false

    # 优先复用灵犀决策后端的 Agnes 配置
    $BackendEnv = "E:\LGSW\backend\.env"
    if (Test-Path $BackendEnv) {
        $Backend = @{}
        Get-Content $BackendEnv | ForEach-Object {
            if ($_ -match "^([A-Z_]+)=(.*)$") { $Backend[$matches[1]] = $matches[2] }
        }
        if ($Backend["LLM_API_KEY"]) {
            $Env = $Env -replace "OFFICE_LLM_BASE_URL=https://apihub.agnes-ai.com/v1", "OFFICE_LLM_BASE_URL=$($Backend['LLM_API_BASE'])"
            $Env = $Env -replace "OFFICE_LLM_API_KEY=sk-xxxxxxxx", "OFFICE_LLM_API_KEY=$($Backend['LLM_API_KEY'])"
            $Env = $Env -replace "OFFICE_LLM_MODEL=agnes-2.0-flash", "OFFICE_LLM_MODEL=$($Backend['LLM_MODEL'])"
            Write-Host "[灵犀办公] 已自动复用 Agnes 配置"
            Set-Content -Path "$Root\.env" -Value $Env -Encoding UTF8
            $Filled = $true
        }
    }

    # 兜底：从 pi 配置里读取 OpenCode Zen 免费模型 key
    $Models = "E:\pi\.pi\agent\models.json"
    if (-not $Filled -and (Test-Path $Models)) {
        try {
            $M = Get-Content $Models -Raw | ConvertFrom-Json
            $Key = $null
            foreach ($Provider in $M.providers.PSObject.Properties) {
                if ($Provider.Value.baseUrl -like "*opencode*") {
                    $Key = $Provider.Value.apiKey
                    break
                }
            }
            if ($Key) {
                $Env = $Env -replace "OFFICE_LLM_API_KEY=sk-xxxxxxxx", "OFFICE_LLM_API_KEY=$Key"
                Set-Content -Path "$Root\.env" -Value $Env -Encoding UTF8
                Write-Host "[灵犀办公] 已自动填入 OpenCode Zen API Key（免费）"
                $Filled = $true
            }
        } catch {
            Write-Host "[灵犀办公] 未能自动读取 pi 的模型 Key，请手动编辑 .env"
        }
    }
    if (-not $Filled) {
        Write-Host "[灵犀办公] 请在 .env 中填写 OFFICE_LLM_API_KEY"
    }
}

# 4. 启动服务
if ($Background) {
    Write-Host "[灵犀办公] 后台启动：http://127.0.0.1:30143"
    $Proc = Start-Process -FilePath $Py `
        -ArgumentList @('-m', 'uvicorn', 'server.main:app', '--host', '127.0.0.1', '--port', '30143') `
        -WorkingDirectory $Root -WindowStyle Hidden `
        -RedirectStandardOutput "$Root\server.out.log" `
        -RedirectStandardError "$Root\server.err.log" `
        -PassThru
    # venv 的 python.exe 可能派生真实解释器子进程，从端口反查实际监听 PID
    $ListenerPid = $null
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 500
        $Line = netstat -ano | Select-String ":30143\s+0\.0\.0\.0:0\s+LISTENING" | Select-Object -First 1
        if ($Line) {
            $ListenerPid = ($Line.Line -split '\s+')[-1]
            break
        }
    }
    if (-not $ListenerPid) { $ListenerPid = $Proc.Id }
    Set-Content -Path "$Root\server.pid" -Value $ListenerPid
    Write-Host "[灵犀办公] 已启动，PID=$ListenerPid（停止：Stop-Process -Id (Get-Content `"$Root\server.pid`")）"
} else {
    Write-Host "[灵犀办公] 启动中：http://127.0.0.1:30143"
    & $Py -m uvicorn server.main:app --host 127.0.0.1 --port 30143
}
