# 亲子交互视频 AI 编码系统

面向亲子互动观察、教育学和心理学研究的辅助行为标注工具。上传编码手册与亲子互动视频后，系统识别对话、分析画面行为，按手册规则逐时间窗编码，并导出 Excel 和 Word 报告。

这里的“编码”是按照研究规则对行为分类标注。

## 工作流程

1. 上传 TXT 或 DOCX 编码手册，解析手册名称、维度、规则和时间窗。
2. 上传视频，通过通义千问语音识别和视频理解获取对话及行为描述。
3. 按时间窗对齐语音与视频信息，根据手册规则生成结构化编码结果。
4. 查看结果，下载以手册命名的 Excel/Word 编码报告。

## 技术栈与目录

- Python、Streamlit、通义千问（DashScope）、FFmpeg、pandas、python-docx。
- `frontend/app.py`：Streamlit 入口。
- `modules/`：手册解析、语音识别、视频理解和流水线编排。
- `config/settings.py`：模型、路径及默认时间窗配置。
- `sources/`：早期开发说明及父母支架编码手册示例。
- `uploads/` 与 `outputs/`：运行时输入和输出，不纳入版本管理。

## 运行

建议使用 Python 3.10，并安装 FFmpeg。

```bash
pip install -r requirements.txt
```

为启动应用的终端或 IDE 设置：

- `DASHSCOPE_API_KEY`：通义千问 API 密钥。
- `FFMPEG_PATH`：FFmpeg 可执行文件路径。默认值为 `ffmpeg`，可通过系统 PATH 查找。

应用不会自动加载 `.env` 文件，需要由运行环境注入上述变量。

```bash
streamlit run frontend/app.py
```

当前默认模型为 `qwen3-asr-flash`、`qwen3-vl-plus` 和 `qwen-plus`，实际可用性取决于云服务支持及账户权限。时间窗优先使用界面设置，默认 5 秒；FFmpeg 路径也可通过界面临时设置。

## 使用与验证说明

本仓库为原项目当前文件的独立上传副本，不包含旧 Git 历史、固定 API 密钥、亲子视频、上传资料、生成报告和缓存。配置中的 API 密钥与 FFmpeg 路径已改为环境变量读取，原本地项目不受影响。

代码通过 Python 语法检查，本次未启动应用或调用云服务。AI 编码用于辅助研究，准确性与一致性需要人工复核。语音识别失败时可能仅依据视频行为编码，应结合具体结果判断其适用性。视频和语音会提交至配置的云模型服务，使用前请确认具有相关资料的处理授权。
