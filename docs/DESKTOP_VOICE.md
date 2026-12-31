# AI Life OS 单机桌面版与全双工语音

## 运行方式

桌面版优先面向 Windows 10/11。程序在本机启动 FastAPI，并用 pywebview 打开原生窗口；服务只监听回环地址，不需要部署公网服务器。

本机数据目录：

- Windows：%LOCALAPPDATA%/PersonalAILifeOS
- 数据库：lifeos.sqlite3
- 上传文件：uploads/
- 语音模型：models/

首次启动会自动创建本地单用户会话。桌面会话只允许本机回环请求，并校验桌面窗口 Origin。

## 开发启动

创建 Python 3.12 虚拟环境，安装 requirements.txt、requirements-desktop.txt 和 requirements-voice.txt，然后运行 python desktop.py。

Windows 需要安装 Microsoft Edge WebView2 Runtime。

## 下载离线语音模型

首次打开语音页后，点击“下载本地语音模型”。程序下载并解压：

- sherpa-onnx 中英文流式 Zipformer 识别模型
- sherpa-onnx 中文 VITS 离线合成模型

语音模型保存在本机模型目录。模型下载需要网络；模型准备完成后，语音识别和语音合成本身在本机运行。

## 全双工行为

- 麦克风持续采集 16 kHz 单声道 PCM，音频只通过本机 WebSocket 发送到本机 API。
- ASR 使用本机 sherpa-onnx 流式识别。
- TTS 使用本机 sherpa-onnx 离线合成，按句生成和发送音频块。
- AI 播报时仍保持麦克风采集；检测到用户插话后取消当前回答与剩余播报。
- 浏览器音频采集启用回声消除、降噪和自动增益。扬声器外放环境可能发生回声误触发，建议使用耳机。

AI 大模型可配置为本机 Ollama 的 OpenAI-compatible 地址，也可以选用现有兼容 API。只有选择云端 API 时，对话文本才会发送到该服务；语音音频仍在本机完成识别和合成。

## Windows 可执行文件

GitHub Actions 的 Windows 桌面构建工作流会打包 dist/PersonalAILifeOS/ 并上传构建产物。WebView2 Runtime 需要在目标电脑上预先安装。语音模型单独首次下载，不打进安装包。
