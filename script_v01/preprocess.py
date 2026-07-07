# -*- coding: utf-8 -*-
"""基础清洗：直接复用原 script 包的预处理逻辑（标点处理本地重写以保护多个区域）。"""
import re

from .toc import find_toc_region


def clean_lines(lines: list[str]) -> list[str]:
    """基础清洗：去除空行、页码行、多余空白。"""
    result = []
    for line in lines:
        stripped = line.strip()
        # 跳过纯空行（保留换行符用于段落结构）
        if not stripped:
            if not result or result[-1].strip():
                result.append('\n')
            continue
        # 跳过独立页码行（如 --- 123 ---）
        if re.match(r'^[-—–\s]*\d+[-—–\s]*$', stripped):
            continue
        # 去除行内多余空格
        cleaned = re.sub(r' {2,}', ' ', line)
        result.append(cleaned)
    return result


def remove_superscripts(lines: list[str]) -> list[str]:
    """去除上标数字（OCR 常见伪影）。"""
    superscript_map = str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹', '0123456789')
    result = []
    for line in lines:
        new_line = line.translate(superscript_map)
        result.append(new_line)
    return result


def split_embedded_headings(lines: list[str]) -> list[str]:
    """拆分嵌入在正文行中的标题（如 `正文内容 # 标题`）。"""
    result = []
    for line in lines:
        stripped = line.strip()
        # 如果行中包含 `# ` 但不在行首，尝试拆分
        if '#' in stripped and not stripped.startswith('#'):
            m = re.search(r'\s+(#{1,6}\s+.+)$', stripped)
            if m:
                heading = m.group(1)
                body = stripped[:m.start()].strip()
                if body:
                    result.append(body + '\n')
                result.append(heading + '\n')
                continue
        result.append(line)
    return result


def merge_broken_chapter_headings(lines: list[str]) -> list[str]:
    """合并被断行的章标题（如 `第` `一章` `标题` → `第一章 标题`）。"""
    result = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        # 检测 "第" + 下一行"X章" + 再下一行标题的模式
        if line == '第' and i + 2 < len(lines):
            next_line = lines[i + 1].strip()
            next_next = lines[i + 2].strip()
            if re.match(r'^[一二三四五六七八九十\d]+章', next_line):
                merged = f'第{next_line} {next_next}'
                result.append(merged + '\n')
                i += 3
                continue
        result.append(lines[i])
        i += 1
    return result


def fix_heading_number_spacing(lines: list[str]) -> list[str]:
    """修复标题编号与文本之间的空格。"""
    result = []
    for line in lines:
        h = parse_heading(line)
        if h:
            # 如 `1.1标题` → `1.1 标题`
            new_text = re.sub(r'^(\d+(?:\.\d+)*)([^\s])', r'\1 \2', h.text)
            if new_text != h.text:
                line = f'{"#" * h.level} {new_text}\n'
        result.append(line)
    return result
from .utils import parse_heading


def _find_protected_areas(lines: list[str]) -> set[int]:
    """收集需要保护有序编号 '.' 的行索引集合。
    保护区域：目录、所有参考文献区域、所有思考题区域。
    """
    protected = set()
    n = len(lines)

    # ── 1. 目录区域（复用新脚本更准确的 TOC 检测） ──
    region = find_toc_region(lines)
    if region:
        protected.update(range(region['start'], region['end']))

    def _protect_section(heading_idx: int, heading_level: int) -> int:
        """保护从 heading_idx 到下一个同级/更高级标题的区域。返回结束索引。"""
        for j in range(heading_idx + 1, n):
            h = parse_heading(lines[j])
            if h and h.level <= heading_level:
                protected.update(range(heading_idx, j))
                return j
        protected.update(range(heading_idx, n))
        return n

    def _protect_plain_section(heading_idx: int) -> int:
        """保护从 heading_idx 到下一个 heading 的区域。返回结束索引。"""
        for j in range(heading_idx + 1, n):
            h = parse_heading(lines[j])
            if h:
                protected.update(range(heading_idx, j))
                return j
        protected.update(range(heading_idx, n))
        return n

    # ── 2. 参考文献区域（迭代所有出现） ──
    i = 0
    while i < n:
        h = parse_heading(lines[i])
        if h and ('参考文献' in h.text or '参考⽂献' in h.text):
            i = _protect_section(i, h.level)
            continue
        i += 1

    # ── 3. 思考题区域（迭代所有出现：heading 或纯文本） ──
    i = 0
    while i < n:
        h = parse_heading(lines[i])
        if h and '思考题' in h.text:
            i = _protect_section(i, h.level)
            continue
        stripped = lines[i].strip()
        if not h and (stripped == '思考题' or stripped.startswith('思考题')):
            i = _protect_plain_section(i)
            continue
        i += 1

    return protected


def normalize_punctuation(lines: list[str]) -> list[str]:
    """统一标点格式，保护目录/参考文献/思考题区域的有序编号 '.'。
    - 正文：半角标点 → 全角（GB/T 15834-2011）
    - 参考文献行：全角标点 → 半角（GB/T 7714）
    - 标题行：全角数字/符号 → 半角（如 ．→. 、４→4）
    """
    result = []
    count = 0
    url_re = re.compile(r'https?://\S+')
    ref_re = re.compile(r'^\[\d+\]')

    ABBREVS = ['e.g.', 'i.e.', 'etc.', 'vs.', 'Mr.', 'Mrs.', 'Dr.',
               'Prof.', 'Fig.', 'Tab.', 'No.', 'vol.', 'pp.', 'et al.']

    # 全角数字 ０-９ → 半角 0-9
    _FULLWIDTH_DIGITS = str.maketrans(
        '０１２３４５６７８９', '0123456789'
    )
    # 全角字母 Ａ-Ｚａ-ｚ → 半角 A-Z a-z
    _FULLWIDTH_ALPHA = str.maketrans(
        'ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ'
        'ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ',
        'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
        'abcdefghijklmnopqrstuvwxyz',
    )

    # 获取受保护行索引（目录/参考文献/思考题区域）
    protected_indices = _find_protected_areas(lines)

    for i, line in enumerate(lines):
        if i in protected_indices:
            result.append(line)
            continue
        if '<' in line and '>' in line:
            result.append(line)
            continue
        if '$' in line or '\\' in line:
            result.append(line)
            continue

        new_line = line

        # 标题行：全角数字、全角字母、全角点号 → 半角（优先于标点转换）
        if parse_heading(line):
            new_line = new_line.translate(_FULLWIDTH_DIGITS)
            new_line = new_line.translate(_FULLWIDTH_ALPHA)
            new_line = new_line.replace('．', '.')
            new_line = new_line.replace('。', '.')  # 编号中的全角句号也转半角（如 1。2 → 1.2）
            if new_line != line:
                count += 1
                result.append(new_line)
                continue

        has_url = bool(url_re.search(line))
        url_placeholders = {}

        # 保护 URL
        if has_url:
            for idx, m in enumerate(url_re.finditer(line)):
                ph = f'\ufffdURL{idx}\ufffd'
                url_placeholders[ph] = m.group()
                new_line = new_line.replace(m.group(), ph, 1)

        is_heading = bool(parse_heading(line))
        is_reference = bool(ref_re.match(line.strip()))

        if is_reference:
            # 参考文献行：全角标点 → 半角（GB/T 7714 格式）
            new_line = new_line.replace('．', '.')
            new_line = new_line.replace('，', ',').replace('。', '.').replace('：', ':')
            new_line = new_line.replace('（', '(').replace('）', ')')
            new_line = new_line.replace('；', ';').replace('、', ',')
            new_line = new_line.replace('？', '?').replace('！', '!')
        else:
            # 非参考文献行：半角标点 → 全角
            if not is_heading:
                temp = new_line
                _PH = '\ufffe'
                # 保护数字间的点（如 1.1）和行尾数字后的点
                temp = re.sub(r'(\d)\.(\d)', lambda m: m.group(1) + _PH + m.group(2), temp)
                temp = re.sub(r'(\d)\.(?=\s|$)', lambda m: m.group(1) + _PH, temp)
                # 保护缩写中的点
                for abbr in ABBREVS:
                    temp = temp.replace(abbr, abbr.replace('.', _PH))
                temp = temp.replace('.', '。')
                temp = temp.replace(_PH, '.')
                new_line = temp

            new_line = new_line.replace('(', '（').replace(')', '）')
            new_line = new_line.replace(':', '：').replace(';', '；').replace(',', '，')
            new_line = new_line.replace('?', '？').replace('!', '！')

        # 恢复 URL
        if url_placeholders:
            for ph, url in url_placeholders.items():
                new_line = new_line.replace(ph, url)

        if new_line != line:
            count += 1
        result.append(new_line)

    if count > 0:
        print(f"🔤 统一了 {count} 行的标点格式")
    return result


def fix_number_separators(lines: list[str]) -> list[str]:
    """修复数字编号中的全角句号/点号（OCR 错误）为半角点号。
    作用于所有行（heading、目录、正文），只修复编号分隔符场景：
    `1。 标题` → `1. 标题`、`1。1` → `1.1`。
    """
    result = []
    count = 0
    for line in lines:
        new_line = re.sub(r'(?<=\d)[。．](?=\s|\d|$)', '.', line)
        if new_line != line:
            count += 1
        result.append(new_line)
    if count > 0:
        print(f"🔧 修复了 {count} 行的编号分隔符")
    return result


def clean_heading_citations(lines: list[str]) -> list[str]:
    """清理标题行末尾的引用标记（如 [8]、[9]）。
    这些引用标记是 OCR 残留，不属于标题文本本身。
    """
    result = []
    count = 0
    citation_re = re.compile(r'\s*\[\d+\]$')
    for line in lines:
        h = parse_heading(line)
        if h:
            new_text = citation_re.sub('', h.text).strip()
            if new_text != h.text:
                line = f'{"#" * h.level} {new_text}\n'
                count += 1
        result.append(line)
    if count > 0:
        print(f"🧹 清理了 {count} 个标题末尾的引用标记")
    return result


def ensure_heading_spacing(lines: list[str]) -> list[str]:
    """确保标题行的 # 标记后、以及编号前缀后有空格。
    
    处理两种场景：
    1. `#1.1 标题` → `# 1.1 标题`（#与内容之间缺少空格）
    2. `## 1.3.2标题` → `## 1.3.2 标题`（编号后缺少空格）
    """
    result = []
    count_hash = 0
    count_num = 0
    
    # 场景1：修复 # 与内容之间缺少空格的情况
    # `#1.1 标题` → `# 1.1 标题`，`##2. 标题` → `## 2. 标题`
    line_re = re.compile(r'^(#{1,6})(\d)', re.MULTILINE)
    
    # 编号前缀正则：匹配 "1.3.2标题"、"1.标题"、"1）标题"，
    # 其中点号/括号属于编号的一部分，不属于标题文本
    num_prefix_re = re.compile(r'^(\d+(?:\.\d+)*\.?[)）]?)\s*([^\s])')
    
    for line in lines:
        new_line = line
        
        # 场景1：# 后直接跟数字 → 加空格
        m = re.match(r'^(#{1,6})(\d)', new_line)
        if m:
            new_line = f'{m.group(1)} {new_line[m.end()-1:]}'
            count_hash += 1
        
        # 场景2：在 heading 内容中，编号后没有空格 → 加空格
        h = parse_heading(new_line)
        if h:
            m = num_prefix_re.match(h.text)
            if m:
                prefix = m.group(1)
                next_char = m.group(2)
                if not next_char.isspace():
                    new_text = f'{prefix} {h.text[m.end()-1:]}'
                    new_line = f'{"#" * h.level} {new_text}\n'
                    count_num += 1
        
        result.append(new_line)
    
    if count_hash > 0:
        print(f"␣ 修复了 {count_hash} 个标题中 # 与数字之间的空格")
    if count_num > 0:
        print(f"␣ 修复了 {count_num} 个标题中编号与标题文本之间的空格")
    return result


def clean_heading_author_suffix(lines: list[str]) -> list[str]:
    """清理标题末尾的作者名粘连（如 '…… 张尚武'、'……谢来荣'）。
    
    适用于所有管道（教材和杂志），在 heading 重建前执行。
    """
    result = []
    count = 0
    # 匹配 ……/··· + 空格 + 2-4个中文字符（可能多个空格分隔的多个名字）
    author_re = re.compile(r'\s*[…·]+\s*[\u4e00-\u9fff]{2,4}(?:\s+[\u4e00-\u9fff]{2,4})*$')
    for line in lines:
        h = parse_heading(line)
        if h:
            new_text = author_re.sub('', h.text).strip()
            if new_text and new_text != h.text:
                line = f'{"#" * h.level} {new_text}\n'
                count += 1
        result.append(line)
    if count > 0:
        print(f"🧹 清理了 {count} 个标题末尾的作者名粘连")
    return result


def basic_clean(raw_md: str) -> list[str]:
    """PaddleOCR 基础清洗：复用原脚本成熟逻辑。"""
    lines = raw_md.splitlines(keepends=True)

    # 原脚本的预处理流水线（标点处理使用本地版本）
    lines = clean_lines(lines)
    lines = normalize_punctuation(lines)
    lines = fix_number_separators(lines)  # 修复 OCR 编号伪影
    lines = remove_superscripts(lines)
    lines = split_embedded_headings(lines)
    lines = merge_broken_chapter_headings(lines)
    lines = fix_heading_number_spacing(lines)
    lines = clean_heading_citations(lines)  # 清理标题末尾引用标记
    lines = clean_heading_author_suffix(lines)  # 清理标题末尾作者名粘连
    lines = ensure_heading_spacing(lines)  # 确保标题空格规范化

    return lines
