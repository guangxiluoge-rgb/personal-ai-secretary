# Personal AI Secretary / AI Life OS

个人 AI 助理。支持长期记忆、AI 对话、健康记录、社交关系管理、个人画像，以及可选的单机桌面运行方式。

## 已落地

- FastAPI + PostgreSQL + Alembic（服务器部署模式）
- JWT 用户注册/登录
- 五层记忆：temporary / working / episodic / semantic / profile
- AI Gateway + 可配置的 OpenAI-compatible Provider
- Gemini Vision 健康视觉分析
- 健康图片预筛、去重、安全上传、分析任务与风险告警
- Health Facts / Trends、每周报告、四周趋势、月度/季度长期画像
- 对话归档、人物/关系事件、会议纪要和风险提醒
- 社交圈、主题、互动事件、关系提醒、社交简报
- 36 问自适应个人画像问卷
- Stripe / 微信支付 / 支付宝支付集成框架
- 管理后台、敏感配置加密、CI 和服务器自动部署工作流
- **单机桌面版基础**：Windows 原生窗口、本机 SQLite、本机数据目录、首次运行本机用户会话
- **本机全双工语音基础**：WebSocket 双向音频、流式中文/英文识别接口、本机中文 TTS、插话打断
- Windows 桌面构建工作流（PyInstaller 目录包）

## 页面

- /mobile：生活助理与社交安全工作台
- /voice：实时全双工语音工作台（桌面版）
- /life-os：对话、归档、关系、防骗、会议
- /social：社交圈与关系简报
- /profile：个人画像
- /health/gallery：健康图片
- /health/history：健康周报历史
- /health/long-term：月度/季度长期健康画像
- /admin：运营管理

## Windows 单机桌面版

桌面版不需要 PostgreSQL，也不依赖公网服务器。程序在当前电脑启动本机 API，用 pywebview 打开原生窗口；所有数据库和上传文件保存在用户本机 AppData 目录。

开发方式：

1. 安装 Python 3.12 和 Microsoft Edge WebView2 Runtime。
2. 安装 requirements.txt、requirements-desktop.txt、requirements-voice.txt。
3. 执行 python desktop.py。

详细说明见 docs/DESKTOP_VOICE.md。Windows 构建产物由 GitHub Actions 的 Windows desktop build 工作流生成，下载 zip 后运行其中的 PersonalAILifeOS.exe。目标机器需要 WebView2 Runtime。

## 全双工语音

首次启动打开 /voice，点击下载本地语音模型。模型文件单独下载，不包含在 Windows 程序压缩包中。模型准备完成后，ASR 与 TTS 在本机执行。AI 大模型可配置为本机 Ollama 或其他 OpenAI-compatible API。使用云端 AI 时，转写后的对话文字会发送到所配置的 API；麦克风音频不发送到云端。

## 服务器模式启动

服务器模式继续使用 PostgreSQL；DESKTOP_MODE 保持 false。复制 .env.example 为 .env，配置 JWT_SECRET、DATABASE_URL、SETTINGS_ENCRYPTION_KEY 等后，运行 docker compose up --build。首次管理员初始化入口为 POST /api/admin/bootstrap。

## 健康模块边界

健康图片先进行本地预筛和用户确认，再上传并分析。面部/舌象分析定位为客观视觉观察、健康管理和风险提示，不替代医疗诊断。
