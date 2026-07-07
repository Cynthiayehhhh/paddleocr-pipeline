# -*- coding: utf-8 -*-
"""正文处理：合并断裂段落等。"""
import re
from .utils import parse_heading


def merge_broken_paragraphs(lines: list[str]) -> list[str]:
    """合并被错误换行的段落（非标题行末尾无标点则与下一行合并）。"""
    result = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        # 跳过空行和标题行
        if not stripped or parse_heading(line):
            result.append(line)
            i += 1
            continue
        # 检查当前行末尾是否有句末标点
        has_ending_punct = bool(re.search(r'[。！？.!?；;]$', stripped))
        # 如果没有句末标点，且下一行不是空行/标题，尝试合并
        if not has_ending_punct and i + 1 < len(lines):
            next_line = lines[i + 1]
            next_stripped = next_line.strip()
            if next_stripped and not parse_heading(next_line) and not next_stripped.startswith('表'):
                merged = stripped + next_stripped
                result.append(merged + '\n')
                i += 2
                continue
        result.append(line)
        i += 1
    return result
