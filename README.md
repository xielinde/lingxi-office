# 灵犀办公套件（Office Suite）

基于 [OfficeCLI](https://github.com/iOfficeAI/OfficeCLI) 打造的本地专业办公套件：

- AI 演示文稿（PPT）
- AI 文档（Word）
- AI 表格（Excel）
- AI 会议纪要（支持音频离线转写，CapsWriter）
- 模板库 + 模板合并
- 文档实时预览（HTML 渲染，无需安装 Office）
- 参考文件上传：对话/演示/文档/表格均可附带 txt、md、csv、Word、Excel、PPT、PDF 等文件，内容自动进入生成上下文

## 快速开始

```powershell
cd E:\LGSW\office-suite
.\start.ps1
```

打开 http://127.0.0.1:30143

后台运行（关掉窗口服务不退出）：

```powershell
.\start.ps1 -Background
# 停止：Stop-Process -Id (Get-Content server.pid)
```

首次启动会自动创建虚拟环境、安装依赖，并尝试从 `E:\pi\.pi\agent\models.json`
自动读取 OpenCode Zen 免费模型 Key。也可以手动编辑 `.env` 切换 Moonshot / Agnes / DeepSeek：

```dotenv
OFFICE_LLM_BASE_URL=https://api.moonshot.cn/v1
OFFICE_LLM_API_KEY=sk-xxxx
OFFICE_LLM_MODEL=moonshot-v1-32k
```

OfficeCLI 二进制（约 33MB）不入库，缺失时会通过
`scripts/fetch-officecli.ps1` 自动下载到 `bin/`；如需离线部署，把该 exe 放入
`bin\officecli\officecli.exe` 即可。

## 音频转会议纪要（可选）

上传音频到「会议纪要」页会自动调用 CapsWriter 离线转写（中英文，本地运行）。
需要本机已安装 [CapsWriter-Offline](https://github.com/HaujetZhao/CapsWriter-Offline)，
默认目录：

```text
D:\创业\语音转文字\CapsWriter离线视频音频转文字_JimmyCat\CapsWriter-Offline-Windows-64bit
```

如果 CapsWriter 在其他位置，在 `.env` 中指定：

```dotenv
OFFICE_CAPSWRITER_DIR=D:\你的目录\CapsWriter-Offline-Windows-64bit
OFFICE_CAPSWRITER_PORT=6016
```

首次转写会启动 CapsWriter 服务端并加载模型（约 1~3 分钟），之后常驻复用。
服务端是否可用可在 `/api/health` 的 `capswriter` 字段查看。

## 参考文件上传

- 「对话助手」和「AI 演示 / AI 文档 / AI 表格」页都带 📎 上传入口，最多同时 5 个文件。
- 支持 `.txt .md .csv .json .docx .pptx .xlsx .pdf` 以及常见图片格式；文本类、Office 文档和 PDF 会自动提取文字供 AI 使用。
- 提取失败或图片类文件会作为“已上传、无文本”的附件保留，不影响生成。

## 目录结构

```
office-suite/
├─ server/          FastAPI 后端
│  ├─ main.py       路由
│  ├─ office.py     OfficeCLI 封装
│  ├─ llm.py        LLM 客户端
│  ├─ generators/   四大工具生成器
│  └─ prompts/      各工具系统提示词
├─ web/             前端单页应用
├─ templates/       模板库
├─ workspace/       产物、预览、上传（自动生成）
└─ start.ps1        一键启动
```

## API 摘要

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| POST | `/api/chat` | SSE 智能对话（可自动调用工具） |
| POST | `/api/generate/{tool}` | 直接生成 slides/doc/sheet/meeting/merge |
| POST | `/api/upload` | 上传文件 |
| POST | `/api/extract` | 上传并提取文档文本 |
| POST | `/api/transcribe` | 上传音/视频并用 CapsWriter 离线转写 |
| GET | `/api/files` | 最近产物 |
| GET | `/api/files/{id}/download` | 下载 |
| GET | `/api/files/{id}/preview` | HTML 预览 |
| DELETE | `/api/files/{id}` | 删除 |
| GET | `/api/templates` | 模板列表 |
