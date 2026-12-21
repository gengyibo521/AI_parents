"""
亲子交互视频AI编码系统 - 配置文件
"""

import os

# 项目根目录（基于settings.py自身位置自动计算）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 千问API配置
QWEN_API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")
QWEN_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"

# ASR语音识别模型配置
# 使用千问3-ASR-Flash模型（支持OpenAI兼容接口）
QWEN_ASR_MODEL = "qwen3-asr-flash"

# 视频理解模型配置
# 使用Qwen3视觉理解模型（支持视频分析）
QWEN_VIDEO_MODEL = "qwen3-vl-plus"

# 文本大模型配置（用于编码）
QWEN_TEXT_MODEL = "qwen-plus"

# 文件上传配置（绝对路径，不依赖运行工作目录）
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
MANUAL_UPLOAD_DIR = os.path.join(BASE_DIR, "uploads", "manuals")
VIDEO_UPLOAD_DIR = os.path.join(BASE_DIR, "uploads", "videos")
OUTPUT_DIR = os.path.join(BASE_DIR, "outputs")

# 默认时间窗间隔（秒）- 当手册未指定时使用
DEFAULT_TIME_WINDOW = 5

# 支持的文件格式
SUPPORTED_MANUAL_FORMATS = ['.txt', '.docx']
SUPPORTED_VIDEO_FORMATS = ['.mp4', '.mov', '.avi']

# FFmpeg路径配置
FFMPEG_PATH = os.environ.get("FFMPEG_PATH", "ffmpeg")