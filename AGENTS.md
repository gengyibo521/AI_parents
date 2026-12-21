# AGENTS.md

亲子交互视频AI编码系统：Streamlit 前端 + 通义千问（ASR / 视频理解 / 文本编码）流水线。项目语言与文档均为中文。

## 运行

```powershell
pip install -r requirements.txt
streamlit run frontend/app.py
```

- 无测试、无 lint/typecheck 配置；验证方式就是实际运行 Streamlit 应用并走一遍三步流程。
- `frontend/app.py` 自行把项目根目录插入 `sys.path`，但模块间均以 `config.settings`、`modules.*` 绝对导入，改目录结构时注意保持包完整性。
- .vscode 使用 conda 管理环境；pycache 显示曾在 Python 3.9 / 3.10 下运行。

## 关键配置（config/settings.py）

- 所有路径基于 `BASE_DIR`（settings.py 自身位置）计算，**不依赖运行工作目录**。
- `QWEN_API_KEY` 直接硬编码在此文件中（勿提交到公开仓库/勿外泄）；API 走 DashScope 的 OpenAI 兼容端点。
- `FFMPEG_PATH` 硬编码为 Windows 本地路径 `D:\myApp\ffmpeg\...`；前端侧边栏可临时覆盖，但改默认值要改 settings.py。

## 架构与调用链

入口 `frontend/app.py` → `modules/pipeline.py`（Pipeline 类，唯一编排层）：

1. `parse_manual()` — modules/manual_parser.py：解析 txt/docx 手册 → `{manual_name, time_window, dimensions, rules}`。手册名取自文件名，输出报告也以此命名。
2. `extract_speech()` — modules/speech_recognition.py：ffmpeg 提取 16kHz 单声道 WAV（失败回退 pydub）→ ASR → `align_speech_to_time_windows()` 按时间窗分组。
3. `analyze_video()` — modules/qwen_client.py：按时间窗逐段调用视频模型。
4. `align_merge()` → `encode()` → `generate_documents()`（pandas 写 Excel、python-docx 写 Word，输出到 `outputs/{手册名}_编码报告.{xlsx,docx}`）。

## 容易踩的坑

- **SOCKS 代理**：本机代理为 SOCKS 模式（127.0.0.1:7897），httpx 需要 `httpx[socks]`（已写入 requirements.txt），否则请求 API 报 `socksio` 缺失。

- **模型接口限制**：`qwen3-asr-flash` 只支持 `chat.completions`，不支持 `audio.transcriptions`；ASR 优先用 DashScope SDK（支持本地文件），未装 dashscope 时回退 OpenAI 兼容模式（Base64）。
- **时间窗优先级**：用户侧边栏设置 > 手册解析值 > `DEFAULT_TIME_WINDOW`(5s)。app.py 会直接改写 `st.session_state.manual_info['time_window']`。
- **大视频分片**：>50MB 时在系统临时目录按 5 分钟切片（ffmpeg `-c copy` 失败则重编码），各片段识别后按偏移量调整时间戳再合并。
- **语音识别容错**：失败/空结果不抛异常（返回 `[]`，仅基于视频行为编码）；但视频分析失败会 raise。前端在语音识别后会检查视频文件是否仍存在（安全软件可能误删）并重新保存。
- `uploads/` 和 `outputs/` 均被 gitignore（仅保留 .gitkeep），测试时临时上传/输出不会入库。

## 参考文档

- `sources/kaifa.txt`（需求）与 `sources/项目结构逻辑.txt`（模块说明）为早期文档，可能与代码有出入；以代码为准。
