"""
千问API客户端封装模块
提供语音识别、视频理解、文本大模型的统一调用接口
"""

import os
import math
import tempfile
import subprocess
from openai import OpenAI
from config.settings import (
    QWEN_API_KEY,
    QWEN_BASE_URL,
    QWEN_ASR_MODEL,
    QWEN_VIDEO_MODEL,
    QWEN_TEXT_MODEL
)

# 尝试导入 DashScope SDK
try:
    import dashscope
    HAS_DASHSCOPE = True
except ImportError:
    HAS_DASHSCOPE = False
    print("⚠️ 未安装 dashscope SDK，将使用 OpenAI 兼容模式（可能不支持本地文件）")


class QwenClient:
    """千问API客户端封装类"""
    
    def __init__(self, ffmpeg_path=None):
        """初始化客户端"""
        self.client = OpenAI(
            api_key=QWEN_API_KEY,
            base_url=QWEN_BASE_URL,
            timeout=300.0  # 设置5分钟超时，适用于大文件处理
        )
        self.ffmpeg_path = ffmpeg_path or 'ffmpeg'
    
    def check_connection(self) -> bool:
        """
        检查API连接是否正常
        
        Returns:
            bool: 连接是否正常
        """
        try:
            # 尝试一个简单的API调用来测试连接
            response = self.client.chat.completions.create(
                model=QWEN_TEXT_MODEL,
                messages=[
                    {"role": "user", "content": "Hello"}
                ],
                max_tokens=5,
                timeout=10
            )
            print("✅ API连接正常")
            return True
        except Exception as e:
            print(f"❌ API连接失败: {str(e)[:100]}")
            print("💡 请检查：")
            print("   1. 网络连接是否正常")
            print("   2. API密钥是否正确")
            print("   3. API服务是否可用")
            return False
    
    def speech_to_text(self, audio_file_path: str, max_retries: int = 3) -> list:
        """
        语音识别（ASR）- 使用千问ASR模型，支持多说话人识别
        qwen3-asr-flash 只支持 chat.completions 接口，不支持 audio.transcriptions
        """
        last_error = None

        # 检查音频文件大小
        audio_size_kb = os.path.getsize(audio_file_path) / 1024
        
        # 对于较大的音频文件，给出特别提示
        if audio_size_kb > 10000:  # 超过10MB
            print(f"💡 提示: 音频文件较大({audio_size_kb:.2f}KB)，可能需要较长时间处理或考虑分割")

        for attempt in range(1, max_retries + 1):
            print(f"📤 正在调用千问ASR API... (尝试 {attempt}/{max_retries})")
            print(f"   音频大小: {audio_size_kb:.2f} KB")

            try:
                # 优先使用 DashScope SDK（支持本地文件）
                if HAS_DASHSCOPE:
                    print(f"   💡 检测到 DashScope SDK，使用官方SDK调用")
                    result = self._asr_via_dashscope(audio_file_path)
                else:
                    # 回退到 chat.completions 方式（需要音频URL或Base64）
                    print(f"   ⚠️ 未安装 DashScope SDK，使用 OpenAI 兼容模式")
                    result = self._asr_via_chat(audio_file_path)

                if result:
                    print(f"✅ ASR API调用成功，识别到 {len(result)} 个片段")
                    return result

                raise Exception("ASR返回空结果")

            except Exception as e:
                last_error = e
                error_msg = str(e)
                print(f"⚠️  第{attempt}次尝试失败: {error_msg[:100]}")
                
                # 检查是否是网络连接错误
                if "Connection" in error_msg or "connection" in error_msg or "timeout" in error_msg or "timed out" in error_msg or "ConnectTimeout" in error_msg or "ReadTimeout" in error_msg:
                    print(f"💡 网络连接问题，请检查：")
                    print(f"   1. 网络连接是否正常")
                    print(f"   2. API服务是否可用")
                    print(f"   3. 防火墙或代理设置")
                    if attempt < max_retries:
                        print(f"   4. 将在 {attempt * 3} 秒后自动重试...")
                
                # 检查是否是API密钥问题
                if "api_key" in error_msg.lower() or "auth" in error_msg.lower() or "401" in error_msg or "403" in error_msg or "Authentication" in error_msg:
                    print(f"💡 API认证问题，请检查：")
                    print(f"   1. API密钥是否正确（config/settings.py中的QWEN_API_KEY）")
                    print(f"   2. API密钥是否已过期")
                    print(f"   3. 账户余额是否充足")

                if attempt < max_retries:
                    import time
                    wait_time = attempt * 5  # 增加重试间隔时间
                    print(f"⏳ 等待 {wait_time} 秒后重试...")
                    time.sleep(wait_time)
                else:
                    break

        print(f"❌ 语音识别失败（已重试{max_retries}次）")
        print(f"   最后错误: {str(last_error)[:200]}")
        import traceback
        traceback.print_exc()
        return []

    def _asr_via_dashscope(self, audio_file_path: str) -> list:
        """使用 DashScope SDK 进行语音识别（推荐方式，支持本地文件），支持多说话人"""
        import pathlib
        
        print(f"   📤 使用 DashScope SDK (MultiModalConversation) 进行语音识别...")
        
        # 设置 API Key
        dashscope.api_key = QWEN_API_KEY
        
        # 检查文件是否存在
        file_path_obj = pathlib.Path(audio_file_path)
        if not file_path_obj.exists():
            raise FileNotFoundError(f"音频文件不存在: {audio_file_path}")
        
        # 获取绝对路径（DashScope SDK 直接支持本地文件路径）
        absolute_path = str(file_path_obj.absolute())
        print(f"   📁 文件路径: {absolute_path}")
        
        # 使用 MultiModalConversation.call() 进行语音识别
        response = dashscope.MultiModalConversation.call(
            model=QWEN_ASR_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": [{"text": "你是一个语音识别助手，请将音频内容完整转录为文字。音频中可能有多个人在对话，请识别出每个人的说话内容，并用以下格式标注：\n[说话人A]: 说话内容\n[说话人B]: 说话内容\n如果无法区分说话人，则直接转录文字。请完整转录所有说话内容，不要遗漏。"}]
                },
                {
                    "role": "user",
                    "content": [
                        {"audio": absolute_path}
                    ]
                }
            ],
            result_format="message"
        )
        
        # 检查响应状态
        if response.status_code != 200:
            raise Exception(f"API错误: {response.code} - {response.message}")
        
        print(f"   ✅ API响应成功")
        
        # 解析结果
        choices = response.output.choices
        if not choices or len(choices) == 0:
            print(f"   ⚠️ API返回空choices")
            return []
        
        message = choices[0].message
        content = message.get('content', [])
        
        if not content or len(content) == 0:
            print(f"   ⚠️ API返回空content")
            return []
        
        # 提取文本
        result_text = ""
        for item in content:
            if isinstance(item, dict) and 'text' in item:
                result_text += item['text']
        
        if not result_text or not result_text.strip():
            print(f"   ⚠️ API返回空文本")
            return []
        
        print(f"   📝 识别文本长度: {len(result_text)} 字符")
        return self._parse_multi_speaker_result(result_text, audio_file_path)

    def _asr_via_chat(self, audio_file_path: str) -> list:
        """通过 chat.completions + input_audio 调用ASR（qwen3-asr-flash唯一支持的方式），支持多说话人"""
        import base64

        print(f"   📤 使用 chat.completions 接口进行语音识别...")
        
        with open(audio_file_path, 'rb') as f:
            audio_data = f.read()
        
        # 检查音频大小，如果超过25MB则拒绝处理（API限制）
        audio_size_mb = len(audio_data) / (1024 * 1024)
        if audio_size_mb > 25:
            print(f"   ⚠️ 音频文件过大({audio_size_mb:.2f}MB)，建议分割成小于25MB的片段")
            raise Exception(f"音频文件过大: {audio_size_mb:.2f}MB > 25MB")
        
        audio_base64 = base64.b64encode(audio_data).decode('utf-8')
        print(f"   📤 音频Base64编码完成，大小: {len(audio_base64) / 1024:.2f} KB")

        response = self.client.chat.completions.create(
            model=QWEN_ASR_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_audio",
                            "input_audio": {
                                "data": f"data:audio/wav;base64,{audio_base64}",
                                "format": "wav"
                            }
                        },
                        {
                            "type": "text",
                            "text": "请将这段音频完整转录为文字。音频中可能有多个人在对话，请识别出每个人的说话内容，并用以下格式标注：\n[说话人A]: 说话内容\n[说话人B]: 说话内容\n如果无法区分说话人，则直接转录文字。请完整转录所有说话内容，不要遗漏。"
                        }
                    ]
                }
            ],
            timeout=300,
            temperature=0.1,
            extra_body={
                "asr_options": {
                    "enable_itn": False
                }
            }
        )
        
        print(f"   ✅ API响应成功")

        result_text = response.choices[0].message.content
        if not result_text or not result_text.strip():
            print(f"   ⚠️ API返回空结果")
            return []

        print(f"   📝 识别文本长度: {len(result_text)} 字符")
        return self._parse_multi_speaker_result(result_text, audio_file_path)
    
    def analyze_video(self, video_file_path: str, time_window: int = 5) -> list:
        """
        视频行为分析
        策略：先按时间窗将视频切分为独立片段，再逐个发送给千问视频模型识别。
        每个片段精确对应一个时间窗，确保视频内容与提示词中的时间描述完全一致。
        
        Args:
            video_file_path: 视频文件路径
            time_window: 时间窗间隔（秒）
            
        Returns:
            list: 每个时间窗的行为描述
            [
                {
                    "window_start": 0,
                    "window_end": 5,
                    "behavior_description": "孩子正在玩积木，家长在旁边观察"
                },
                ...
            ]
        """
        try:
            # 获取视频时长
            duration = self._get_media_duration(video_file_path)
            print(f"📹 视频时长: {duration:.2f}秒")
            
            total_windows = math.ceil(duration / time_window)
            print(f"⏱️  时间窗数量: {total_windows} (每{time_window}秒)")
            
            result = []
            for idx in range(total_windows):
                start = idx * time_window
                end = min(start + time_window, duration)
                
                print(f"\n🔍 分析时间窗 [{start:.1f}-{end:.1f}秒] ({idx+1}/{total_windows})...")
                
                # 先按时间窗精确切分视频片段
                clip_path = self._extract_time_window_clip(video_file_path, start, end)
                if not clip_path:
                    print(f"   ⚠️ 时间窗片段切分失败，跳过")
                    result.append({
                        "window_start": start,
                        "window_end": end,
                        "behavior_description": f"[{start:.1f}-{end:.1f}秒] 视频片段切分失败"
                    })
                    continue
                
                # 调用视频理解API分析该片段
                description = self._call_video_api(clip_path, start, end)
                
                # 删除临时片段文件
                try:
                    os.remove(clip_path)
                except OSError:
                    pass
                
                result.append({
                    "window_start": start,
                    "window_end": end,
                    "behavior_description": description
                })
            
            print(f"\n✅ 视频分析完成，共{len(result)}个时间窗")
            return result
            
        except Exception as e:
            print(f"❌ 视频分析失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return []
    
    def encode_data(self, prompt: str) -> dict:
        """
        文本大模型编码（根据手册规则进行编码）
        
        Args:
            prompt: 包含编码规则和数据的提示词
            
        Returns:
            dict: 结构化编码结果（JSON格式）
        """
        try:
            print(f"📝 开始编码，提示词长度: {len(prompt)} 字符")
            
            response = self.client.chat.completions.create(
                model=QWEN_TEXT_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": "你是一个专业的亲子交互视频编码助手。请严格按照给定的编码规则对数据进行分析，输出标准的JSON格式结果。只编码明确匹配的项目，模糊或不一致的内容不编。"
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.1,
                response_format={"type": "json_object"},
                timeout=300  # 增加超时时间以处理复杂编码任务
            )
            
            # 解析JSON响应
            import json
            result = json.loads(response.choices[0].message.content)
            
            # 验证结果
            if 'results' not in result:
                print(f"⚠️ 编码结果缺少 'results' 字段: {list(result.keys())}")
                return {}
            
            results_count = len(result.get('results', []))
            print(f"✅ 编码完成，共 {results_count} 个时间窗的编码结果")
            
            # 显示前3个结果用于调试
            if results_count > 0:
                print(f"📊 前3个时间窗编码结果:")
                for i, r in enumerate(result['results'][:3]):
                    print(f"   [{i}] {r.get('window_start', 0)}-{r.get('window_end', 0)}秒: {r.get('encodings', {})}")
            
            return result
            
        except Exception as e:
            print(f"❌ 编码失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return {}
    
    def _get_media_duration(self, media_file_path: str) -> float:
        """获取媒体文件时长（秒），使用ffprobe"""
        cmd = [
            'ffprobe',
            '-v', 'error',
            '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1',
            media_file_path
        ]
        # 多次重试
        for attempt in range(3):
            try:
                result = subprocess.run(cmd, capture_output=True, text=True,
                                        encoding='utf-8', errors='ignore', timeout=15)
                duration_str = result.stdout.strip()
                if duration_str:
                    duration = float(duration_str)
                    if duration > 0:
                        return duration
                print(f"   ⚠️ 第{attempt+1}次获取时长失败: 返回值='{duration_str}'")
            except Exception as e:
                print(f"   ⚠️ 第{attempt+1}次获取时长异常: {e}")
        # 所有重试失败，抛出异常让上层处理
        raise RuntimeError(f"无法获取视频时长: {media_file_path}")
    
    def _parse_multi_speaker_result(self, text: str, media_file_path: str) -> list:
        """
        解析多说话人ASR结果，将 [说话人X]: 内容 格式解析为带说话人标签的片段
        如果模型未按格式返回，则回退到普通句子分割
        """
        import re
        total_duration = self._get_media_duration(media_file_path)
        
        # 尝试匹配 [说话人X]: 内容 格式
        pattern = r'\[(.*?)\]\s*:\s*([^\[]+)'
        matches = re.findall(pattern, text)
        
        if matches:
            # 成功解析出多说话人格式
            segments = []
            for speaker, content in matches:
                content = content.strip()
                if not content:
                    continue
                # 按句子进一步细分
                sentences = re.split(r'[。！？!?；;\n]', content)
                sentences = [s.strip() for s in sentences if s.strip()]
                for s in sentences:
                    segments.append({
                        "speaker": speaker.strip(),
                        "text": s
                    })
            
            if segments:
                # 按说话人轮次均分时间
                duration_per = total_duration / len(segments) if segments else 0
                result = []
                for idx, seg in enumerate(segments):
                    result.append({
                        "start_time": round(idx * duration_per, 2),
                        "end_time": round((idx + 1) * duration_per, 2),
                        "speaker": seg["speaker"],
                        "text": seg["text"],
                        "confidence": 1.0
                    })
                print(f"   📊 解析到 {len(result)} 个多说话人语音片段")
                speakers = set(s["speaker"] for s in result)
                print(f"   👥 检测到说话人: {', '.join(sorted(speakers))}")
                return result
        
        # 回退：按句子分割，尝试从文本中推断说话人
        print(f"   ⚠️ 未检测到多说话人格式，回退到普通句子分割")
        sentences = re.split(r'[。！？!?；;\n]', text)
        sentences = [s.strip() for s in sentences if s.strip()]
        duration_per = total_duration / len(sentences) if sentences else 0
        
        result = []
        for idx, s in enumerate(sentences):
            result.append({
                "start_time": round(idx * duration_per, 2),
                "end_time": round((idx + 1) * duration_per, 2),
                "speaker": "说话人1",
                "text": s,
                "confidence": 1.0
            })
        
        print(f"   📊 分割为 {len(result)} 个语音片段")
        return result
    
    def _call_video_api(self, clip_file_path: str, start: float, end: float) -> str:
        """
        调用千问视频理解API分析指定时间窗的行为
        传入的 clip_file_path 已经是按时间窗精确切分好的片段，直接发送即可。
        如果片段仍然过大（>20MB），进行压缩处理。
        """
        import base64

        try:
            clip_size_mb = os.path.getsize(clip_file_path) / (1024 * 1024)
            print(f"   📤 发送视频片段到API... (大小: {clip_size_mb:.2f} MB, 时间: {start:.1f}-{end:.1f}秒)")

            # 如果片段仍然过大，进行压缩
            if clip_size_mb > 20:
                print(f"   📦 视频片段过大 ({clip_size_mb:.2f} MB)，压缩中...")
                compressed_path = self._compress_clip(clip_file_path)
                if compressed_path:
                    try:
                        os.remove(clip_file_path)
                    except OSError:
                        pass
                    clip_file_path = compressed_path
                    clip_size_mb = os.path.getsize(clip_file_path) / (1024 * 1024)
                    print(f"   ✅ 压缩后: {clip_size_mb:.2f} MB")
                else:
                    print(f"   ⚠️ 压缩失败，仍使用原始片段 ({clip_size_mb:.2f} MB)")

            with open(clip_file_path, 'rb') as f:
                video_data = f.read()

            video_base64 = base64.b64encode(video_data).decode('utf-8')

            prompt = f"""请分析这段视频中的亲子交互行为。

这段视频对应原始视频的 {start:.1f}-{end:.1f} 秒时间段。

重点关注：
1. 孩子和家长的动作、表情、互动方式
2. 使用的玩具或物品
3. 互动的性质（教学、游戏、安抚等）
4. 双方的情绪状态

请用简洁的中文描述这个时间段内发生的主要行为。"""

            response = self.client.chat.completions.create(
                model=QWEN_VIDEO_MODEL,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "video_url",
                                "video_url": {
                                    "url": f"data:video/mp4;base64,{video_base64}"
                                }
                            },
                            {
                                "type": "text",
                                "text": prompt
                            }
                        ]
                    }
                ],
                timeout=300
            )

            description = response.choices[0].message.content.strip()
            print(f"   ✅ 分析完成")
            return description

        except Exception as e:
            error_msg = str(e)
            print(f"   ⚠️  API调用失败: {error_msg[:150]}")
            if "Request entity too large" in error_msg or "413" in error_msg:
                print(f"   💡 视频片段过大，建议使用更小的时间窗间隔")
            return f"[{start:.1f}-{end:.1f}秒] 视频分析失败: {error_msg[:100]}"

    def _extract_time_window_clip(self, video_path: str, start: float, end: float) -> str:
        """
        按时间窗精确切分视频片段
        使用重编码模式确保精确到帧级别的时间裁剪。
        
        Args:
            video_path: 原始视频路径
            start: 开始时间（秒）
            end: 结束时间（秒）
            
        Returns:
            str: 切分后的视频片段路径，失败返回 None
        """
        duration = end - start
        if duration <= 0:
            return None

        clip_path = os.path.join(
            tempfile.gettempdir(),
            f"tw_{os.path.basename(video_path)}_{start:.1f}_{end:.1f}.mp4"
        )

        # 方案1：-ss 在 -i 之前（快速定位关键帧）+ 重编码
        # 不传 -copyts，让 ffmpeg 自动将输出时间戳归零，确保生成的文件有效
        cmd = [
            self.ffmpeg_path, '-y',
            '-ss', str(start),
            '-i', video_path,
            '-t', str(duration),
            '-c:v', 'libx264', '-preset', 'fast',
            '-c:a', 'aac',
            clip_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True,
                                encoding='utf-8', errors='ignore', timeout=60)

        # 检查文件是否有效（returncode==0 且 文件存在 且 大小>0）
        def _is_valid_file(path):
            return (result.returncode == 0 and os.path.exists(path)
                    and os.path.getsize(path) > 0)

        if _is_valid_file(clip_path):
            clip_size_mb = os.path.getsize(clip_path) / (1024 * 1024)
            print(f"   ✂️ 已切分时间窗片段: {start:.1f}-{end:.1f}秒 ({clip_size_mb:.2f} MB)")
            return clip_path

        # 方案1失败，尝试方案2：-ss 在 -i 之后（输出前定位），精确但慢
        print(f"   ⚠️ 方案1裁剪失败，尝试方案2（-ss在-i后）")
        cmd = [
            self.ffmpeg_path, '-y',
            '-i', video_path,
            '-ss', str(start),
            '-t', str(duration),
            '-accurate_seek',
            '-avoid_negative_ts', '1',
            '-c:v', 'libx264', '-preset', 'fast',
            '-c:a', 'aac',
            clip_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True,
                                encoding='utf-8', errors='ignore', timeout=60)

        if _is_valid_file(clip_path):
            clip_size_mb = os.path.getsize(clip_path) / (1024 * 1024)
            print(f"   ✂️ 已切分时间窗片段: {start:.1f}-{end:.1f}秒 ({clip_size_mb:.2f} MB)")
            return clip_path

        # 方案2也失败，尝试方案3：流复制（可能不精确到帧，但至少能拿到内容）
        print(f"   ⚠️ 方案2也失败，尝试快速方案（流复制）")
        cmd = [
            self.ffmpeg_path, '-y',
            '-ss', str(start),
            '-i', video_path,
            '-t', str(duration),
            '-c', 'copy',
            clip_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True,
                                encoding='utf-8', errors='ignore', timeout=30)

        if _is_valid_file(clip_path):
            clip_size_mb = os.path.getsize(clip_path) / (1024 * 1024)
            print(f"   ✂️ 已切分时间窗片段（流复制）: {start:.1f}-{end:.1f}秒 ({clip_size_mb:.2f} MB)")
            return clip_path

        print(f"   ❌ 所有裁剪方案均失败")
        return None

    def _compress_clip(self, clip_path: str, target_max_mb: int = 12) -> str:
        """压缩视频片段到指定大小以下（避免base64后超过API限制）"""
        comp_path = os.path.join(
            tempfile.gettempdir(),
            f"comp_{os.path.basename(clip_path)}"
        )

        # 用较低码率重新编码压缩
        cmd = [
            self.ffmpeg_path, '-y',
            '-i', clip_path,
            '-c:v', 'libx264', '-preset', 'fast',
            '-crf', '28',  # 较高CRF=更强压缩（23=默认，28=较小体积）
            '-c:a', 'aac', '-b:a', '64k',  # 降低音频码率
            comp_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True,
                                encoding='utf-8', errors='ignore', timeout=120)

        if result.returncode != 0 or not os.path.exists(comp_path):
            print(f"   ⚠️ 压缩失败: {result.stderr[:100]}")
            try:
                os.remove(comp_path)
            except OSError:
                pass
            return None

        # 如果还是太大，降分辨率再压一次
        comp_size_mb = os.path.getsize(comp_path) / (1024 * 1024)
        if comp_size_mb > target_max_mb:
            print(f"   📦 压缩后仍较大 ({comp_size_mb:.2f} MB)，降分辨率再压缩...")
            smaller_path = os.path.join(
                tempfile.gettempdir(),
                f"small_{os.path.basename(clip_path)}"
            )
            cmd = [
                self.ffmpeg_path, '-y',
                '-i', comp_path,
                '-c:v', 'libx264', '-preset', 'fast',
                '-crf', '30',
                '-c:a', 'aac', '-b:a', '32k',
                '-vf', 'scale=min(640,iw):min(480,ih):force_original_aspect_ratio=decrease',
                smaller_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True,
                                    encoding='utf-8', errors='ignore', timeout=120)
            try:
                os.remove(comp_path)
            except OSError:
                pass
            if result.returncode == 0 and os.path.exists(smaller_path):
                comp_path = smaller_path
                print(f"   ✅ 降分辨率压缩完成: {os.path.getsize(comp_path) / (1024 * 1024):.2f} MB")
            else:
                print(f"   ⚠️ 二次压缩失败")
                return None

        return comp_path