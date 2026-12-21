"""
流水线模块 - 串联手册解析、语音识别、视频分析、对齐编码、文档生成
"""

import os
import pandas as pd
from docx import Document
from modules.manual_parser import ManualParser
from modules.speech_recognition import SpeechRecognition
from modules.qwen_client import QwenClient
from config.settings import OUTPUT_DIR, FFMPEG_PATH
import subprocess
import tempfile


class Pipeline:
    """端到端处理流水线"""

    def __init__(self, ffmpeg_path=None):
        # 如果没有提供ffmpeg_path，则使用配置文件中的默认路径
        if ffmpeg_path is None:
            ffmpeg_path = FFMPEG_PATH
        self.parser = ManualParser()
        self.speech_rec = SpeechRecognition(ffmpeg_path=ffmpeg_path)
        self.qwen = QwenClient(ffmpeg_path=ffmpeg_path)
        self.max_video_size_mb = 50  # 设置最大视频大小为50MB，超过则进行预处理

    # ---- 对外接口 ----

    def parse_manual(self, file_path: str) -> dict:
        """解析编码手册"""
        result = self.parser.parse(file_path)
        if not result or not result.get('manual_name'):
            raise ValueError("手册解析失败：未能提取有效信息")
        return result

    def extract_speech(self, video_path: str) -> list:
        """从视频中提取语音并识别（容错：失败返回空列表，不阻断流程）"""
        if not os.path.exists(video_path):
            print(f"❌ 视频文件不存在: {video_path}")
            return []
        video_size_mb = os.path.getsize(video_path) / (1024 * 1024)
        
        if video_size_mb > self.max_video_size_mb:
            print(f"📦 语音识别：视频过大({video_size_mb:.2f}MB > {self.max_video_size_mb}MB)，开始分片处理...")
            
            # 分割视频
            split_videos = self._split_video_for_analysis(video_path)
            
            if not split_videos:
                print("⚠️ 语音识别：视频分割失败")
                return []
            
            # 分别处理每个片段的语音
            all_speech_results = []
            for split_video, time_offset in split_videos:
                print(f"🔊 语音识别片段: {time_offset}s开始...")
                try:
                    result = self.speech_rec.process_video_speech(split_video)
                    if result:
                        # 调整时间戳
                        adjusted_result = []
                        for item in result:
                            adjusted_item = item.copy()
                            adjusted_item['start_time'] = item['start_time'] + time_offset
                            adjusted_item['end_time'] = item['end_time'] + time_offset
                            adjusted_result.append(adjusted_item)
                        all_speech_results.extend(adjusted_result)
                    
                    # 删除临时文件
                    try:
                        os.remove(split_video)
                        print(f"🗑️ 已删除临时语音识别片段: {split_video}")
                    except OSError:
                        pass  # 忽略删除失败
                except Exception as e:
                    print(f"⚠️ 语音识别片段失败: {e}")
                    continue
            
            print(f"✅ 语音识别分片处理完成，共获取{len(all_speech_results)}个语音片段")
            return all_speech_results
        else:
            # 正常处理小视频
            try:
                result = self.speech_rec.process_video_speech(video_path)
                if not result:
                    print("⚠️ 语音识别未获取到片段，将仅使用视频行为数据")
                return result or []
            except Exception as e:
                print(f"⚠️ 语音识别异常: {e}，将仅使用视频行为数据")
                return []

    def _split_video_for_analysis(self, video_path: str, max_duration: int = 300) -> list:
        """将大视频按时间长度分割成多个片段用于分析
        Args:
            video_path: 原始视频路径
            max_duration: 最大单个片段时长（秒），默认300秒（5分钟）
        Returns:
            list: 包含分割后视频路径和时间偏移的信息列表
        """

        # 获取视频总时长
        cmd = [
            'ffprobe',
            '-v', 'error',
            '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1',
            video_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='ignore')
        total_duration = float(result.stdout.strip())
        
        print(f"🎬 视频总时长: {total_duration:.2f}秒，最大片段时长: {max_duration}秒")
        
        if total_duration <= max_duration:
            return [(video_path, 0)]
        
        # 需要分割视频
        temp_files = []
        start_time = 0
        
        while start_time < total_duration:
            end_time = min(start_time + max_duration, total_duration)
            duration = end_time - start_time
            
            # 创建临时文件
            temp_video_path = os.path.join(
                tempfile.gettempdir(), 
                f"temp_split_{os.path.basename(video_path)}_{start_time}_{end_time}.mp4"
            )
            
            # 使用ffmpeg分割视频
            cmd = [
                self.qwen.ffmpeg_path or 'ffmpeg',
                '-y',  # 覆盖输出文件
                '-ss', str(start_time),  # 开始时间
                '-t', str(duration),  # 持续时间
                '-i', video_path,  # 输入文件
                '-c', 'copy',  # 复制流，不重新编码（更快）
                temp_video_path
            ]
            
            subprocess_result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='ignore')
            
            if subprocess_result.returncode != 0:
                # 如果-c copy失败，尝试重新编码
                cmd = [
                    self.qwen.ffmpeg_path or 'ffmpeg',
                    '-y',
                    '-ss', str(start_time),
                    '-t', str(duration),
                    '-i', video_path,
                    '-c:v', 'libx264',
                    '-c:a', 'aac',
                    '-strict', 'experimental',
                    temp_video_path
                ]
                subprocess_result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='ignore')
                
                if subprocess_result.returncode != 0:
                    print(f"⚠️ 视频分割失败: {subprocess_result.stderr}")
                    continue
            
            temp_files.append((temp_video_path, start_time))
            print(f"✂️ 已创建视频片段: {start_time}s-{end_time}s -> {temp_video_path}")
            start_time = end_time
        
        return temp_files

    def analyze_video(self, video_path: str, time_window: int) -> list:
        """
        分析视频行为
        内部由 QwenClient.analyze_video() 按时间窗切分后逐个识别，
        每个时间窗片段精确对应，无需在此层再做分片处理。
        """
        if not os.path.exists(video_path):
            raise FileNotFoundError(
                f"视频文件不存在: {video_path}\n"
                f"请确认文件已正确上传并保存到服务器"
            )
        video_size_mb = os.path.getsize(video_path) / (1024 * 1024)
        print(f"📹 视频大小: {video_size_mb:.2f}MB")
        
        # QwenClient.analyze_video() 内部会按时间窗切分并逐个识别
        result = self.qwen.analyze_video(video_path, time_window)
        
        if not result:
            raise RuntimeError("视频分析失败：未获取到任何行为描述")
        return result

    def align_merge(self, speech_result: list, video_result: list, time_window: int) -> list:
        """对齐合并语音和视频结果，支持多说话人"""
        aligned = self.speech_rec.align_speech_to_time_windows(speech_result, time_window)
        merged = []
        for vw in video_result:
            ws = vw['window_start']
            window_data = aligned.get(ws, {"speakers": {}, "segments": []})
            
            # 构建多说话人语音文本
            speaker_texts = []
            for speaker, texts in window_data["speakers"].items():
                combined = '，'.join(texts)
                speaker_texts.append(f"[{speaker}]: {combined}")
            
            speech_text = '；'.join(speaker_texts) if speaker_texts else ''
            
            merged.append({
                'window_start': ws,
                'window_end': vw['window_end'],
                'speech': speech_text,
                'speakers': window_data["speakers"],  # 保留说话人分组信息
                'behavior': vw['behavior_description']
            })
        return merged

    def encode(self, merged_data: list, manual_info: dict) -> dict:
        """动态编码：根据手册规则对对齐数据进行编码"""
        print(f"🔍 开始编码，merged_data 数量: {len(merged_data)}")
        
        if not merged_data:
            raise RuntimeError("编码失败：没有可用的合并数据")
        
        # 显示前3个数据样本用于调试
        print(f"📊 前3个时间窗数据样本:")
        for i, m in enumerate(merged_data[:3]):
            print(f"   [{i}] {m.get('window_start', 0)}-{m.get('window_end', 0)}秒 | 语音: {m.get('speech', '')[:30]}... | 行为: {m.get('behavior', '')[:30]}...")
        
        prompt = self._build_prompt(merged_data, manual_info)
        result = self.qwen.encode_data(prompt)
        
        if not result:
            raise RuntimeError("编码失败：模型未返回有效结果")
        
        # 验证返回的时间窗数量
        results_count = len(result.get('results', []))
        expected_count = len(merged_data)
        
        if results_count != expected_count:
            print(f"⚠️ 警告：编码结果数量({results_count})与输入数据数量({expected_count})不一致")
        
        return result

    def generate_documents(self, encoding_result: dict, manual_info: dict, merged_data: list) -> tuple:
        """生成Excel和Word文档，返回(xlsx_path, docx_path)"""
        name = manual_info['manual_name']
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        xlsx = os.path.join(OUTPUT_DIR, f"{name}_编码报告.xlsx")
        docx = os.path.join(OUTPUT_DIR, f"{name}_编码报告.docx")
        self._gen_excel(encoding_result, manual_info, merged_data, xlsx)
        self._gen_word(encoding_result, manual_info, merged_data, docx)
        return xlsx, docx

    # ---- 内部方法 ----

    def _build_prompt(self, merged_data, manual_info) -> str:
        """构建编码提示词（含多说话人信息）"""
        dims = manual_info.get('dimensions', [])
        rules = manual_info.get('rules', {})
        tw = manual_info.get('time_window', 5)

        dim_lines = []
        for d in dims:
            line = f"- {d['name']}"
            if d.get('children'):
                line += "（" + "、".join(c['name'] for c in d['children']) + "）"
            dim_lines.append(line)

        rule_parts = []
        for key, label in [('definitions', '定义'), ('examples', '示例'), ('exclusions', '不编规则')]:
            items = rules.get(key, [])
            if items:
                rule_parts.append(f"【{label}】\n" + "\n".join(items))

        data_lines = []
        for m in merged_data:
            speech = m['speech']
            # 如果有说话人信息，在语音前标注
            speakers = m.get('speakers', {})
            if speakers:
                speaker_detail = " | ".join(
                    f"{s}: {'，'.join(t)}" for s, t in speakers.items()
                )
                data_lines.append(
                    f"[{m['window_start']}-{m['window_end']}秒] 语音({speaker_detail}) | 行为: {m['behavior']}"
                )
            else:
                data_lines.append(
                    f"[{m['window_start']}-{m['window_end']}秒] 语音: {speech} | 行为: {m['behavior']}"
                )

        return f"""请根据编码手册规则，对亲子交互视频数据逐时间窗编码。

编码维度：
{chr(10).join(dim_lines)}

编码规则：
{chr(10).join(rule_parts)}

视频数据（共{len(merged_data)}个时间窗）：
{chr(10).join(data_lines)}

要求：
1. 严格按上述维度编码，只编码明确匹配项，模糊/不一致标注"不编"
2. 必须对上述所有{len(merged_data)}个时间窗进行编码，不要遗漏任何一个
3. 输出JSON格式：{{"results": [{{"window_start": 0, "window_end": {tw}, "encodings": {{"维度名": "编码值"}}}}, {{"window_start": {tw}, "window_end": {tw*2}, "encodings": {{"维度名": "编码值"}}}}, ...]}}
4. results数组必须包含所有时间窗的编码结果，数量必须与视频数据中的时间窗数量一致"""

    def _gen_excel(self, encoding_result, manual_info, merged_data, path):
        """生成Excel报告"""
        results = encoding_result.get('results', [])
        merged_map = {m['window_start']: m for m in merged_data}
        rows = []
        for r in results:
            ws = r.get('window_start', 0)
            m = merged_map.get(ws, {})
            row = {
                '时间窗': f"{r.get('window_start', 0)}-{r.get('window_end', 0)}秒",
                '语音内容': m.get('speech', ''),
                '行为描述': m.get('behavior', ''),
            }
            row.update(r.get('encodings', {}))
            rows.append(row)
        pd.DataFrame(rows).to_excel(path, index=False, engine='openpyxl')

    def _gen_word(self, encoding_result, manual_info, merged_data, path):
        """生成Word报告"""
        doc = Document()
        name = manual_info['manual_name']
        doc.add_heading(f'{name} 编码报告', level=0)
        doc.add_paragraph(f"时间窗间隔: {manual_info.get('time_window', 5)}秒")

        results = encoding_result.get('results', [])
        merged_map = {m['window_start']: m for m in merged_data}
        doc.add_heading('编码明细', level=1)

        for r in results:
            ws = r.get('window_start', 0)
            we = r.get('window_end', 0)
            m = merged_map.get(ws, {})
            doc.add_heading(f'{ws}-{we}秒', level=2)
            doc.add_paragraph(f"语音: {m.get('speech', '无')}")
            doc.add_paragraph(f"行为: {m.get('behavior', '无')}")
            tbl = doc.add_table(rows=1, cols=2)
            tbl.rows[0].cells[0].text = '维度'
            tbl.rows[0].cells[1].text = '编码'
            for dim, val in r.get('encodings', {}).items():
                row = tbl.add_row()
                row.cells[0].text = str(dim)
                row.cells[1].text = str(val)
        doc.save(path)