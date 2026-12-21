"""
文件处理工具函数
"""

import os
from config.settings import MANUAL_UPLOAD_DIR, VIDEO_UPLOAD_DIR, OUTPUT_DIR


def save_uploaded_file(uploaded_file, target_dir: str) -> str:
    """
    保存上传的文件到指定目录（含写入验证）
    
    Args:
        uploaded_file: Streamlit上传的文件对象
        target_dir: 目标目录
        
    Returns:
        str: 保存后的文件路径
        
    Raises:
        FileNotFoundError: 如果保存后文件不存在（可能被安全软件拦截）
    """
    os.makedirs(target_dir, exist_ok=True)
    file_path = os.path.join(target_dir, uploaded_file.name)
    
    with open(file_path, 'wb') as f:
        f.write(uploaded_file.getbuffer())
    
    # 验证文件确实已写入磁盘
    if not os.path.exists(file_path):
        raise FileNotFoundError(
            f"文件保存后未找到，可能被安全软件拦截: {file_path}"
        )
    
    return file_path


def ensure_directories():
    """确保所有必要的目录存在"""
    dirs = [
        MANUAL_UPLOAD_DIR,
        VIDEO_UPLOAD_DIR,
        OUTPUT_DIR
    ]
    for d in dirs:
        os.makedirs(d, exist_ok=True)
