"""亲子交互视频AI编码系统 - Streamlit前端"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
from modules.pipeline import Pipeline
from utils.file_utils import save_uploaded_file, ensure_directories
from config.settings import MANUAL_UPLOAD_DIR, VIDEO_UPLOAD_DIR, SUPPORTED_MANUAL_FORMATS, SUPPORTED_VIDEO_FORMATS, DEFAULT_TIME_WINDOW

st.set_page_config(page_title="亲子交互视频AI编码系统", page_icon="🎬", layout="wide")
st.title("🎬 亲子交互视频AI编码系统")

ensure_directories()

# 初始化session state
for k, v in {'step': 1, 'manual_info': None, 'merged_data': None,
             'encoding_result': None, 'xlsx_path': None, 'docx_path': None}.items():
    if k not in st.session_state:
        st.session_state[k] = v

# 侧边栏
with st.sidebar:
    st.header("⚙️ 配置")
    ffmpeg_path = st.text_input("FFmpeg路径（可选）", placeholder="如不在PATH中请填写完整路径")
    
    # 用户自定义时间窗（优先级最高）
    user_time_window = st.number_input(
        "⏱️ 时间窗大小（秒）",
        min_value=1, max_value=60, value=DEFAULT_TIME_WINDOW,
        help="设置视频/音频分析的时间窗口大小（秒）。用户设置 > 手册指定 > 系统默认"
    )
    
    if st.button("🔄 重新开始"):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()

pipeline = Pipeline(ffmpeg_path=ffmpeg_path or None)

# ---- Step 1: 上传手册 ----
st.header("📖 1. 上传编码手册")
manual_file = st.file_uploader(
    f"选择手册文件 ({'/'.join(SUPPORTED_MANUAL_FORMATS)})",
    type=[f.lstrip('.') for f in SUPPORTED_MANUAL_FORMATS],
    key='manual_upload'
)

if manual_file and st.button("解析手册", key='parse_btn'):
    try:
        path = save_uploaded_file(manual_file, MANUAL_UPLOAD_DIR)
        with st.spinner("正在解析手册..."):
            info = pipeline.parse_manual(path)
        st.session_state.manual_info = info
        st.session_state.step = 2
        st.success(f"解析完成: **{info['manual_name']}** | 时间窗: {info['time_window']}秒 | 维度数: {len(info['dimensions'])}")
        with st.expander("查看手册详情"):
            st.json({"手册名称": info['manual_name'], "时间窗间隔": f"{info['time_window']}秒",
                     "编码维度": [d['name'] for d in info['dimensions']]})
    except Exception as e:
        st.error(f"手册解析失败: {e}")

# ---- Step 2: 上传视频并分析 ----
if st.session_state.manual_info:
    st.header("🎥 2. 上传视频并分析")
    video_file = st.file_uploader(
        f"选择视频文件 ({'/'.join(SUPPORTED_VIDEO_FORMATS)})",
        type=[f.lstrip('.') for f in SUPPORTED_VIDEO_FORMATS],
        key='video_upload'
    )

    if video_file and st.button("开始分析", key='analyze_btn'):
        try:
            video_path = save_uploaded_file(video_file, VIDEO_UPLOAD_DIR)
            # 用户自定义时间窗优先级最高，覆盖手册解析值
            tw = user_time_window
            st.session_state.manual_info['time_window'] = tw

            # 语音识别（容错：失败不阻断）
            with st.spinner("语音识别中..."):
                speech_result = pipeline.extract_speech(video_path)
            if speech_result:
                # 统计说话人信息
                speakers = set(s.get('speaker', '未知') for s in speech_result)
                st.info(f"语音识别: {len(speech_result)} 个片段 | 👥 检测到说话人: {', '.join(sorted(speakers))}")
            else:
                st.warning("⚠️ 语音识别未获取到片段，将仅基于视频行为进行编码")

            # 确保视频文件在分析前仍然存在（某些情况可能被安全软件误删）
            if not os.path.exists(video_path):
                st.warning("⚠️ 视频文件在语音识别后丢失，正在重新保存...")
                video_path = save_uploaded_file(video_file, VIDEO_UPLOAD_DIR)
                st.info(f"✅ 视频文件已重新保存: {os.path.basename(video_path)}")

            # 视频行为分析
            with st.spinner("视频行为分析中..."):
                video_result = pipeline.analyze_video(video_path, tw)
            st.info(f"视频分析: {len(video_result)} 个时间窗")

            # 对齐合并
            merged = pipeline.align_merge(speech_result, video_result, tw)
            st.session_state.merged_data = merged

            # 动态编码
            with st.spinner("根据手册规则编码中..."):
                encoding_result = pipeline.encode(merged, st.session_state.manual_info)
            st.session_state.encoding_result = encoding_result
            st.success("编码完成！")
        except Exception as e:
            st.error(f"分析失败: {e}")

# ---- Step 3: 结果与下载 ----
if st.session_state.encoding_result:
    st.header("📊 3. 编码结果")
    encoding_result = st.session_state.encoding_result

    with st.expander("查看原始编码JSON"):
        st.json(encoding_result)

    if st.button("📄 生成报告文档", key='gen_doc'):
        try:
            with st.spinner("生成Excel和Word文档..."):
                xlsx, docx = pipeline.generate_documents(
                    encoding_result,
                    st.session_state.manual_info,
                    st.session_state.merged_data
                )
            st.session_state.xlsx_path = xlsx
            st.session_state.docx_path = docx
            st.success("文档生成完成！")
        except Exception as e:
            st.error(f"文档生成失败: {e}")

    if st.session_state.xlsx_path:
        st.divider()
        col1, col2 = st.columns(2)
        with col1:
            with open(st.session_state.xlsx_path, 'rb') as f:
                st.download_button("📥 下载 Excel 报告", f,
                                   file_name=os.path.basename(st.session_state.xlsx_path),
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        with col2:
            with open(st.session_state.docx_path, 'rb') as f:
                st.download_button("📥 下载 Word 报告", f,
                                   file_name=os.path.basename(st.session_state.docx_path),
                                   mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
