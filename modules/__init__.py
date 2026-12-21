"""
模块包
包含核心功能模块：
- manual_parser: 手册解析
- qwen_client: 千问API客户端
- speech_recognition: 语音识别
"""

from modules.manual_parser import ManualParser
from modules.qwen_client import QwenClient
from modules.speech_recognition import SpeechRecognition

__all__ = ['ManualParser', 'QwenClient', 'SpeechRecognition']