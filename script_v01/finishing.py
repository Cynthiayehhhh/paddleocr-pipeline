# -*- coding: utf-8 -*-
"""收尾处理：去除多余空行、参考文献、表标题格式等。"""
import re
from .utils import parse_heading


def trim_references(lines: list[str]) -> list[str]:
    """去除参考文献部分（从"参考文献"标题开始到文档结束）。"""
    result = []
    in_refs = False
    for line in lines:
        h = parse_heading(line)
        if h and '参考文献' in h.text:
            in_refs = True
            continue
        if in_refs and h and h.level <= 2:
            in_refs = False
        if not in_refs:
            result.append(line)
    return result


def ensure_blank_before_table_captions(lines: list[str]) -> list[str]:
    """确保表标题前有空行。"""
    result = []
    for i, line in enumerate(lines):
        if re.match(r'^表\d+', line.strip()):
            if result and result[-1].strip():
                result.append('\n')
        result.append(line)
    return result


def remove_excessive_blank_lines(lines: list[str]) -> list[str]:
    """去除多余空行（连续空行最多保留2个）。"""
    result = []
    blank_count = 0
    for line in lines:
        if line.strip() == '':
            blank_count += 1
            if blank_count <= 2:
                result.append(line)
        else:
            blank_count = 0
            result.append(line)
    # 去除末尾空行
    while result and result[-1].strip() == '':
        result.pop()
    return result
