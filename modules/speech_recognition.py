"""
语音识别模块
提供从视频中提取音频、语音识别、说话人分离等功能
"""

import os
import subprocess
import tempfile
from typing import List, Dict, Optional
from pydub import AudioSegment
from modules.qwen_client import QwenClient


class SpeechRecognition:
    """语音识别处理类"""
    
    def __init__(self, ffmpeg_path=None):
        """
        初始化语音识别器
        
        Args:
            ffmpeg_path: FFmpeg可执行文件路径（可选）
        """
        self.qwen_client = QwenClient()
        self.ffmpeg_path = ffmpeg_path
    
    def extract_audio_from_video(self, video_path: str, output_audio_path: str = None) -> str:
        """
        从视频中提取音频
        
        Args:
            video_path: 视频文件路径
            output_audio_path: 输出音频文件路径（可选）
            
        Returns:
            str: 提取的音频文件路径
        """
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"视频文件不存在: {video_path}")
        
        # 如果未指定输出路径，则自动生成
        if output_audio_path is None:
            base_name = os.path.splitext(os.path.basename(video_path))[0]
            output_audio_path = os.path.join(
                os.path.dirname(video_path),
                f"{base_name}_audio.wav"
            )
        
        try:
            # 使用ffmpeg提取音频
            ffmpeg_cmd = self.ffmpeg_path or 'ffmpeg'
            cmd = [
                ffmpeg_cmd,
                '-i', video_path,
                '-vn',  # 不处理视频
                '-acodec', 'pcm_s16le',  # 音频编码
                '-ar', '16000',  # 采样率16kHz
                '-ac', '1',  # 单声道
                '-y',  # 覆盖输出文件
                output_audio_path
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='ignore'
            )
            
            if result.returncode != 0:
                raise Exception(f"FFmpeg错误: {result.stderr}")
            
            print(f"✅ 音频提取成功: {output_audio_path}")
            return output_audio_path
            
        except Exception as e:
            print(f"❌ 音频提取失败: {str(e)}")
            # 尝试使用pydub作为备选方案
            return self._extract_audio_with_pydub(video_path, output_audio_path)
    
    def _extract_audio_with_pydub(self, video_path: str, output_audio_path: str) -> str:
        """
        使用pydub提取音频（备选方案）
        
        Args:
            video_path: 视频文件路径
            output_audio_path: 输出音频文件路径
            
        Returns:
            str: 提取的音频文件路径
        """
        try:
            # 加载视频文件
            audio = AudioSegment.from_file(video_path)
            
            # 转换为单声道、16kHz采样率
            audio = audio.set_channels(1).set_frame_rate(16000)
            
            # 导出为WAV格式
            audio.export(output_audio_path, format="wav")
            
            print(f"✅ 音频提取成功（pydub）: {output_audio_path}")
            return output_audio_path
            
        except Exception as e:
            raise Exception(f"pydub音频提取失败: {str(e)}")
    
    def _split_audio_for_recognition(self, audio_path: str, max_duration: int = 300) -> list:
        """
        将长音频分割成多个片段用于识别
        Args:
            audio_path: 原始音频路径
            max_duration: 最大单个片段时长（秒），默认300秒（5分钟）
        Returns:
            list: 包含分割后音频路径和时间偏移的信息列表
        """
        # 获取音频总时长
        audio = AudioSegment.from_file(audio_path)
        total_duration = len(audio) / 1000.0  # 转换为秒
        
        print(f"🎵 音频总时长: {total_duration:.2f}秒，最大片段时长: {max_duration}秒")
        
        if total_duration <= max_duration:
            return [(audio_path, 0)]
        
        # 需要分割音频
        temp_files = []
        start_time = 0
        
        while start_time < total_duration:
            end_time = min(start_time + max_duration, total_duration)
            duration = end_time - start_time
            
            # 创建临时文件
            temp_audio_path = os.path.join(
                tempfile.gettempdir(), 
                f"temp_audio_split_{os.path.basename(audio_path)}_{start_time}_{end_time}.wav"
            )
            
            # 截取音频片段
            start_ms = int(start_time * 1000)
            end_ms = int(end_time * 1000)
            segment = audio[start_ms:end_ms]
            segment.export(temp_audio_path, format="wav")
            
            temp_files.append((temp_audio_path, start_time))
            print(f"✂️ 已创建音频片段: {start_time}s-{end_time}s -> {temp_audio_path}")
            start_time = end_time
        
        return temp_files

    def _merge_speech_results(self, split_results: list, split_infos: list) -> list:
        """合并分割音频的识别结果，调整时间戳"""
        merged_result = []
        
        for result, (temp_path, time_offset) in zip(split_results, split_infos):
            if result:
                # 调整时间戳
                for item in result:
                    adjusted_item = item.copy()
                    adjusted_item['start_time'] = item['start_time'] + time_offset
                    adjusted_item['end_time'] = item['end_time'] + time_offset
                    merged_result.append(adjusted_item)
        
        # 按开始时间排序
        merged_result.sort(key=lambda x: x['start_time'])
        return merged_result

    def recognize_speech(self, audio_path: str) -> List[Dict]:
        """
        语音识别（调用千问ASR API），支持长音频自动分片处理
        Args:
            audio_path: 音频文件路径
        Returns:
            list: 识别结果列表，每个元素包含时间戳、说话人、文本
        """
        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"音频文件不存在: {audio_path}")
        
        # 先检查API连接
        print("🔍 检查API连接...")
        if not self.qwen_client.check_connection():
            print("⚠️ API连接异常，但将继续尝试识别...")
        
        # 获取音频时长
        try:
            audio = AudioSegment.from_file(audio_path)
            duration_seconds = len(audio) / 1000.0
            print(f"🎤 开始语音识别: {audio_path} (时长: {duration_seconds:.2f}秒)")
        except:
            print(f"🎤 开始语音识别: {audio_path} (时长: 未知)")
            duration_seconds = 0
        
        # 如果音频太长(>5分钟)，进行分片处理
        if duration_seconds > 300:
            print(f"📦 音频过长({duration_seconds:.2f}s > 300s)，开始分片处理...")
            split_audios = self._split_audio_for_recognition(audio_path)
            if not split_audios:
                print("⚠️ 音频分割失败")
                return []
            
            split_results = []
            for split_audio, time_offset in split_audios:
                print(f"🔍 识别音频片段: {time_offset}s开始...")
                try:
                    result = self.qwen_client.speech_to_text(split_audio)
                    split_results.append(result)
                    try:
                        os.remove(split_audio)
                        print(f"🗑️ 已删除临时音频片段: {split_audio}")
                    except OSError:
                        pass
                except Exception as e:
                    print(f"⚠️ 音频片段识别失败: {e}")
                    split_results.append([])
                    continue
            
            result = self._merge_speech_results(split_results, split_audios)
            print(f"✅ 音频分片识别完成，合并后共{len(result)}个语音片段")
        else:
            try:
                result = self.qwen_client.speech_to_text(audio_path)
                if result:
                    print(f"✅ 语音识别完成，共 {len(result)} 个片段")
                else:
                    print("⚠️ 语音识别结果为空")
            except Exception as e:
                print(f"❌ 语音识别失败: {str(e)}")
                result = []
        
        return result
    
    def process_video_speech(self, video_path: str, output_audio_path: str = None) -> List[Dict]:
        """
        处理视频中的语音（提取音频 + 语音识别）
        
        Args:
            video_path: 视频文件路径
            output_audio_path: 输出音频文件路径（可选）
            
        Returns:
            list: 语音识别结果
        """
        # 步骤1: 提取音频
        audio_path = self.extract_audio_from_video(video_path, output_audio_path)
        
        # 步骤2: 语音识别
        speech_result = self.recognize_speech(audio_path)
        
        return speech_result
    
    def align_speech_to_time_windows(
        self,
        speech_result: List[Dict],
        time_window: int = 5
    ) -> Dict[int, Dict[str, List[Dict]]]:
        """
        将语音识别结果按时间窗对齐，每个时间窗内按说话人分组
         
        Args:
            speech_result: 语音识别结果列表（每个元素含 speaker, text, start_time, end_time）
            time_window: 时间窗间隔（秒）
             
        Returns:
            dict: 按时间窗分组的语音数据，每个时间窗内按说话人分组
            {
                0: {
                    "speakers": {
                        "妈妈": ["今天天气真好", "我们去公园吧"],
                        "孩子": ["好呀好呀"]
                    },
                    "segments": [ {...}, {...} ]  # 原始片段列表
                },
                5: { ... },
                ...
            }
        """
        aligned_data = {}
         
        for segment in speech_result:
            start_time = segment.get('start_time', 0)
             
            # 计算所属的时间窗
            window_start = int(start_time // time_window) * time_window
             
            if window_start not in aligned_data:
                aligned_data[window_start] = {
                    "speakers": {},
                    "segments": []
                }
             
            aligned_data[window_start]["segments"].append(segment)
            
            # 按说话人分组
            speaker = segment.get('speaker', '未知')
            text = segment.get('text', '')
            if speaker not in aligned_data[window_start]["speakers"]:
                aligned_data[window_start]["speakers"][speaker] = []
            aligned_data[window_start]["speakers"][speaker].append(text)
         
        # 打印统计信息
        total_windows = len(aligned_data)
        multi_speaker_windows = sum(
            1 for w in aligned_data.values() if len(w["speakers"]) > 1
        )
        print(f"✅ 语音数据已按 {time_window} 秒时间窗对齐，共 {total_windows} 个时间窗")
        print(f"   👥 其中 {multi_speaker_windows} 个时间窗检测到多人说话")
        for ws, data in sorted(aligned_data.items()):
            speaker_info = ", ".join(
                f"{s}({len(t)}句)" for s, t in data["speakers"].items()
            )
            print(f"   [{ws}-{ws+time_window}秒] {speaker_info}")
         
        return aligned_data
