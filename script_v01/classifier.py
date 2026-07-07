# -*- coding: utf-8 -*-
"""文档类型分类器：基于目录特征判断文档类型。"""
import re
from .toc import find_toc_region
from .utils import parse_heading


def classify_document(lines: list[str], toc_entries: list[tuple[str, str]]) -> str:
    """基于目录特征判断文档类型。
    
    返回:
        'textbook' — 教材/专著（目录有完整层级）
        'magazine' — 杂志/论文集/案例汇编（目录扁平，文章标题为 plaintext）
    """
    if not toc_entries:
        return 'magazine'
    
    total = len(toc_entries)
    if total == 0:
        return 'magazine'
    
    # 指标1：多级编号条目占比（1.1, 2.3.1 等）
    multi_level = sum(1 for t, _ in toc_entries if re.search(r'\d+\.\d+', t))
    
    # 指标2：结构性标题占比（第x章、原理xxx）
    structural = sum(1 for t, _ in toc_entries
                    if re.match(r'第[一二三四五六七八九十\d]+章|原理\s+\w+\d+', t))
    
    # 指标3：纯文本条目占比（无编号前缀，杂志文章标题特征）
    plain_text = sum(1 for t, _ in toc_entries
                     if not re.match(r'[一二三四五六七八九十\d]+[.．、]|（\d+）|^\(\d+\)', t))
    
    # 教材判定：多级编号多 或 有结构性标题
    if multi_level / total > 0.15 or structural / total > 0.03:
        return 'textbook'
    
    # 杂志判定：纯文本条目占绝大多数
    if plain_text / total > 0.55:
        return 'magazine'
    
    # 默认保守回退到教材
    return 'textbook'


def extract_section_titles(lines: list[str]) -> list[tuple[str, int]]:
    """从目录中提取板块标题及其层级。
    
    杂志/论文集的目录中，板块标题通常以 heading 标记出现
    （如 `#### 主题专访`、`##### 区域国土空间规划实践`）。
    
    返回: [(title, level), ...]
    """
    region = find_toc_region(lines)
    if not region:
        return []
    
    section_titles = []
    for line in lines[region['start']:region['end']]:
        h = parse_heading(line)
        if not h:
            continue
        text = h.text.strip()
        # 板块标题特征：短文本、不含3位以上页码数字
        if len(text) < 30 and not re.search(r'\d{3,}', text):
            section_titles.append((text, h.level))
    
    return section_titles
