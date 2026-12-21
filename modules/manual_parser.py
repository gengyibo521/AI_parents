"""
手册解析模块
支持解析txt和docx格式的编码手册，提取：
- 手册名称
- 时间窗间隔
- 编码维度树
- 编码规则（定义、示例、不编规则）
"""

import os
import re
from typing import Dict, List, Optional
from docx import Document


class ManualParser:
    """编码手册解析器"""
    
    def __init__(self):
        """初始化解析器"""
        self.manual_name = ""
        self.time_window = 5  # 默认5秒
        self.dimensions = []  # 编码维度树
        self.rules = {
            "definitions": [],  # 编码定义
            "examples": [],     # 编码示例
            "exclusions": []    # 不编规则
        }
    
    def parse(self, file_path: str) -> Dict:
        """
        解析手册文件
        
        Args:
            file_path: 手册文件路径（.txt或.docx）
            
        Returns:
            dict: 解析后的结构化数据
            {
                "manual_name": "手册名称",
                "time_window": 5,
                "dimensions": [...],
                "rules": {
                    "definitions": [...],
                    "examples": [...],
                    "exclusions": [...]
                }
            }
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"手册文件不存在: {file_path}")
        
        # 根据文件扩展名选择解析方法
        ext = os.path.splitext(file_path)[1].lower()
        
        if ext == '.txt':
            return self._parse_txt(file_path)
        elif ext == '.docx':
            return self._parse_docx(file_path)
        else:
            raise ValueError(f"不支持的文件格式: {ext}")
    
    def _parse_txt(self, file_path: str) -> Dict:
        """解析txt格式手册"""
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        return self._parse_content(file_path, content)
    
    def _parse_docx(self, file_path: str) -> Dict:
        """解析docx格式手册"""
        doc = Document(file_path)
        content = '\n'.join([para.text for para in doc.paragraphs])
        return self._parse_content(file_path, content)
    
    def _parse_content(self, file_path: str, content: str) -> Dict:
        """解析手册内容的公共流程"""
        self.manual_name = os.path.splitext(os.path.basename(file_path))[0]
        self._extract_time_window(content)
        self._extract_dimensions(content)
        self._extract_rules(content)
        return self._get_result()
    
    def _extract_time_window(self, content: str):
        """从内容中提取时间窗间隔"""
        # 匹配模式："时间窗"、"间隔"、"秒"等关键词
        patterns = [
            r'时间窗[\s:：]*?(\d+)\s*秒',
            r'间隔[\s:：]*?(\d+)\s*秒',
            r'每[\s:：]*?(\d+)\s*秒',
            r'(\d+)\s*秒.*(?:时间窗|间隔)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, content, re.IGNORECASE)
            if match:
                self.time_window = int(match.group(1))
                return
    
    def _extract_dimensions(self, content: str):
        """从内容中提取编码维度（层级结构）"""
        dimensions = []
        
        # 常见的维度标题模式
        dimension_headers = [
            r'(?:编码维度|维度|分类)[\s:：]',
            r'(?:一|二|三|四|五|六|七|八|九|十)[、\.]',
        ]
        
        lines = content.split('\n')
        current_dimension = None
        
        for line in lines:
            line = line.strip()
            
            # 检测是否是一级维度（如：一、语言行为）
            for header_pattern in dimension_headers:
                if re.match(header_pattern, line):
                    # 提取维度名称
                    dim_name = re.sub(r'^[一二三四五六七八九十]+[、\.]\s*', '', line)
                    dim_name = re.sub(r'^(?:编码维度|维度|分类)[\s:：]\s*', '', dim_name)
                    
                    current_dimension = {
                        "name": dim_name.strip(),
                        "level": 1,
                        "children": []
                    }
                    dimensions.append(current_dimension)
                    break
            
            # 检测是否是二级维度（如：1.1 或 (1) 或 - ）
            if current_dimension:
                sub_patterns = [
                    r'^(\d+\.\d+)\s+(.+)',  # 1.1 xxx
                    r'^\((\d+)\)\s*(.+)',     # (1) xxx
                    r'^[-•]\s*(.+)',          # - xxx
                ]
                
                for pattern in sub_patterns:
                    match = re.match(pattern, line)
                    if match:
                        if len(match.groups()) == 2:
                            sub_name = match.group(2)
                        else:
                            sub_name = match.group(1)
                        
                        current_dimension["children"].append({
                            "name": sub_name.strip(),
                            "level": 2,
                            "children": []
                        })
                        break
        
        self.dimensions = dimensions
    
    def _extract_rules(self, content: str):
        """提取编码规则（定义、示例、不编规则）"""
        # 分段提取不同规则
        sections = content.split('\n\n')
        
        current_section = None
        for section in sections:
            section_lower = section.lower()
            
            # 检测章节标题
            if any(keyword in section_lower for keyword in ['定义', '说明']):
                current_section = 'definitions'
                # 提取内容（去掉标题行）
                lines = section.split('\n')[1:]
                self.rules['definitions'].extend([l.strip() for l in lines if l.strip()])
            
            elif any(keyword in section_lower for keyword in ['示例', '例子']):
                current_section = 'examples'
                lines = section.split('\n')[1:]
                self.rules['examples'].extend([l.strip() for l in lines if l.strip()])
            
            elif any(keyword in section_lower for keyword in ['不编', '排除', '例外']):
                current_section = 'exclusions'
                lines = section.split('\n')[1:]
                self.rules['exclusions'].extend([l.strip() for l in lines if l.strip()])
            
            elif current_section:
                # 继续添加到当前章节
                lines = section.split('\n')
                self.rules[current_section].extend([l.strip() for l in lines if l.strip()])
    
    def _get_result(self) -> Dict:
        """返回解析结果"""
        return {
            "manual_name": self.manual_name,
            "time_window": self.time_window,
            "dimensions": self.dimensions,
            "rules": self.rules
        }
