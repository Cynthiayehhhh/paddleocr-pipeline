# -*- coding: utf-8 -*-
"""目录提取与锚点匹配。"""
import re
from .config import TOC_TITLE_RE, PLAIN_TOC_RE, MIN_SUBSTRING_MATCH_LEN
from .utils import parse_heading, extract_clean_title, is_chapter_title, _number_prefix


# 目录条目匹配：支持半角/全角点号、页码后缀
_TOC_ENTRY_RE = re.compile(
    r'^(?:第[一二三四五六七八九十\d]+章|\d+(?:[.．。]\d+)*)\s*.*\d{1,3}$'
)


def _is_toc_line(s: str) -> bool:
    if PLAIN_TOC_RE.match(s):
        return True
    if _TOC_ENTRY_RE.match(s) and len(s) < 80:
        return True
    return False


def _strip_page_suffix(s: str) -> str:
    """去除目录条目末尾的页码后缀。"""
    # 格式1：………页码 / ……页码 / ….页码
    s = re.sub(r'(?:[.。…·]+\s*|\s+)\d{1,3}$', '', s).strip()
    # 格式2：*/页码
    s = re.sub(r'\s*/\s*\d{1,3}$', '', s).strip()
    # 格式3：尾部 *
    s = re.sub(r'\s*/$', '', s).strip()
    # 格式4：尾部括号数字（如（128）、(0021)）
    s = re.sub(r'[（(]\d{2,4}[）)]$', '', s).strip()
    return s


def _strip_trailing_numbers(s: str) -> str:
    """去除目录条目中紧贴标题文本的页码数字（如 '大数据相关概念010'）。
    这种格式出现在 OCR 识别的 plaintext 目录中，编号和标题之间没有分隔符。"""
    # 只在中文/字母后面紧贴的2-4位数字视为页码
    s = re.sub(r'([\u4e00-\u9fff\w])\d{2,4}$', r'\1', s).strip()
    return s


def find_toc_region(lines: list[str]):
    """查找目录区域。返回 {'start': int, 'end': int, 'mode': str, 'level': int} 或 None。"""
    MAX_TOC_SCAN = 600

    # ── heading 模式：文件内已有 # 目录 标记 ──
    for i, line in enumerate(lines):
        if TOC_TITLE_RE.match(line.strip()):
            level = len(re.match(r'^(#{1,6})', line.strip()).group(1))
            for j in range(i + 1, min(len(lines), i + 1 + MAX_TOC_SCAN)):
                h = parse_heading(lines[j])
                if h:
                    if h.level == 1:
                        return {'start': i, 'end': j, 'mode': 'heading', 'level': level}
                    if h.level <= level and (
                        re.match(r'^\d+[.\s]', h.text)
                        or re.match(r'^第[一二三四五六七八九十\d]+章', h.text)
                        or h.text in ('绪论', '前言', '引言', '导论', '概述')
                    ):
                        return {'start': i, 'end': j, 'mode': 'heading', 'level': level}
            return {'start': i, 'end': min(len(lines), i + 1 + MAX_TOC_SCAN),
                    'mode': 'heading', 'level': level}

    # ── plaintext 模式 ──
    # 策略1：先找 heading 模式的第一个章标题（与旧脚本一致）
    first_chapter_heading = None
    for i, line in enumerate(lines):
        h = parse_heading(line)
        if h and is_chapter_title(h.text):
            first_chapter_heading = i
            break

    if first_chapter_heading is not None:
        first_toc = None
        for i in range(first_chapter_heading):
            s = lines[i].strip()
            if not s or parse_heading(s):
                continue
            if PLAIN_TOC_RE.match(s):
                first_toc = i
                break
        if first_toc is not None:
            return {'start': first_toc, 'end': first_chapter_heading,
                    'mode': 'plaintext', 'level': 1}

    # 策略2：找纯文本章标题，向后扫描连续目录行
    first_chapter_plain = None
    for i, line in enumerate(lines):
        s = line.strip()
        h = parse_heading(line)
        if not h and is_chapter_title(s):
            first_chapter_plain = i
            break

    if first_chapter_plain is not None:
        # 情况A：之前存在目录行
        first_toc = None
        for i in range(first_chapter_plain):
            s = lines[i].strip()
            if not s or parse_heading(s):
                continue
            if _is_toc_line(s):
                first_toc = i
                break
        if first_toc is not None:
            return {'start': first_toc, 'end': first_chapter_plain,
                    'mode': 'plaintext', 'level': 1}

        # 情况B：first_chapter_plain 本身是目录条目，向后扫描
        s = lines[first_chapter_plain].strip()
        if _is_toc_line(s):
            end = first_chapter_plain + 1
            non_toc_count = 0
            while end < len(lines):
                s2 = lines[end].strip()
                if not s2:
                    end += 1
                    continue
                if parse_heading(s2):
                    break
                if _is_toc_line(s2):
                    end += 1
                    non_toc_count = 0
                    continue
                non_toc_count += 1
                if non_toc_count > 2:
                    break
                end += 1
            return {'start': first_chapter_plain, 'end': end,
                    'mode': 'plaintext', 'level': 1}

    return None


def _is_non_toc_junk(text: str) -> bool:
    """判断是否为明显不是目录条目的出版信息、CIP数据等噪音。"""
    junk_patterns = [
        r'^ISBN',
        r'^编委会',
        r'^主编',
        r'^执行主编',
        r'^本期主编',
        r'^编辑\s',
        r'^责任编辑',
        r'^责任校对',
        r'^平面设计',
        r'^主办单位',
        r'^地址\s',
        r'^网址\s',
        r'^邮编',
        r'^出版发行',
        r'^策划制作',
        r'^印刷\s',
        r'^开本\s',
        r'^印\s*张',
        r'^字数\s',
        r'^印数\s',
        r'^版\s*次',
        r'^书号',
        r'^定价',
        r'^中国版本图书馆',
        r'^CIP',
        r'^图书在版编目',
        r'^Ⅰ[．.]',
        r'^国土.*主编',
        r'^\d{4}年\d+月',
        r'^\d+-\d+\(\d+\)',
        r'^\d+\.\d+元',
    ]
    for pat in junk_patterns:
        if re.search(pat, text):
            return True
    # 过长的文本（正常目录条目通常不超过60字符）
    if len(text) > 60:
        return True
    return False


def parse_toc_entries(lines: list[str]) -> list[tuple[str, str]]:
    """从目录区域提取 (full_title, clean_text) 列表。"""
    region = find_toc_region(lines)
    if not region:
        return []
    start, end = region['start'], region['end']
    entries = []
    for line in lines[start:end]:
        s = line.strip()
        h = parse_heading(s)
        if h:
            s = h.text
        if not s:
            continue
        # 去除页码后缀（支持多种格式）
        text_no_page = _strip_page_suffix(s)
        # 去除前导页码与编号粘连（如 001第1章、0021.1、0121.3）
        text_no_page = re.sub(r'^(\d{2,3})(?=\d[.．。]|第)', '', text_no_page).strip()
        # 过滤出版信息、CIP数据等噪音
        if _is_non_toc_junk(text_no_page):
            continue
        # 将编号中的全角句号/点号统一为半角点号
        text_no_page = re.sub(r'(\d+)[。．](\d+)', r'\1.\2', text_no_page)
        text_no_page = re.sub(r'(?<=\d)[。．](?=\s|\d|$)', '.', text_no_page)
        # 额外去除标题文本中紧贴的页码数字（plaintext 目录 OCR 特有）
        text_no_page = _strip_trailing_numbers(text_no_page)
        clean = extract_clean_title(text_no_page)
        if clean:
            entries.append((text_no_page, clean))
    if entries:
        entries = _strip_leading_page_numbers(entries)
    if entries:
        print(f"📖 从 {region['mode']} 目录中提取了 {len(entries)} 个标题条目")
    return entries


def _strip_leading_page_numbers(entries: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """根据编号连续性判断并去除目录条目开头的页码数字。

    目录序号特征：1-2位，连续递增（间隔≈1）。
    页码特征：通常是3位或以上，在目录中不连续（间隔>5）。
    """
    if len(entries) < 3:
        return entries

    # 收集以3位或以上数字开头的条目
    indexed_nums = []
    for i, (full_title, _) in enumerate(entries):
        m = re.match(r'^(\d{3,})\s+', full_title)
        if m:
            indexed_nums.append((i, int(m.group(1))))

    if len(indexed_nums) < 2:
        return entries

    # 检查数字的连续性
    nums = [n for _, n in indexed_nums]
    gaps = [nums[i + 1] - nums[i] for i in range(len(nums) - 1)]
    avg_gap = sum(gaps) / len(gaps)

    # 平均间隔 > 5 且没有间隔为1的（排除真正的连续序号）
    if avg_gap > 5 and not any(g == 1 for g in gaps):
        result = list(entries)
        for idx, _ in indexed_nums:
            full_title, _ = result[idx]
            new_title = re.sub(r'^\d{3,}\s+', '', full_title)
            new_clean = extract_clean_title(new_title)
            result[idx] = (new_title, new_clean)
        print(f"  🔢 去除 {len(indexed_nums)} 个开头页码数字")
        return result

    return entries


def _number_depth(text: str) -> int:
    m = re.match(r'^(\d+(?:[.．。]\d+)*)', text)
    if m:
        prefix = m.group(1)
        depth = prefix.count('.') + prefix.count('。') + prefix.count('．') + 1
        # 如果编号后紧跟着分隔符（如 `1. 标题` 中的 `.`），说明还有一级
        remaining = text[m.end():].lstrip()
        if remaining and remaining[0] in '.．。':
            depth += 1
        return depth
    return 0


def apply_toc_to_headings(lines: list[str], toc_entries: list[tuple[str, str]]) -> list[str]:
    """用目录条目修正正文标题。"""
    if not toc_entries:
        return lines
    result = []
    matched = 0
    for line in lines:
        h = parse_heading(line)
        if not h:
            result.append(line)
            continue
        hashes = '#' * h.level
        ht = h.text
        replacement = None

        for full_title, clean_text in toc_entries:
            heading_clean = extract_clean_title(ht)
            if not heading_clean:
                continue

            # 1. 前缀匹配
            if full_title.startswith(ht):
                if re.match(r'^\d+$', ht):
                    continue
                if is_chapter_title(ht):
                    continue
                replacement = full_title
                break

            # 2. 完全匹配（清理后）
            if heading_clean == clean_text:
                hp = _number_prefix(ht)
                tp = _number_prefix(full_title)
                if (not hp or not tp or hp == tp or tp.startswith(hp)):
                    if is_chapter_title(ht):
                        continue
                    replacement = full_title
                break

            # 3. 子串匹配（增加编号前缀一致性检查 + 长度比例保护）
            if len(clean_text) >= MIN_SUBSTRING_MATCH_LEN and clean_text in heading_clean:
                # 防止短目录条目（如子板块标题）错误替换长正文标题
                if len(clean_text) < len(heading_clean) * 0.5:
                    continue
                hp = _number_prefix(ht)
                tp = _number_prefix(full_title)
                if hp and tp:
                    if not (hp.startswith(tp) or tp.startswith(hp)):
                        continue
                    if hp.startswith(tp) and hp != tp:
                        continue
                    if tp.startswith(hp) and tp != hp:
                        continue
                if not hp and tp:
                    continue
                if not (is_chapter_title(full_title) and re.match(r'^\d+(?:\.\d+)+', ht)):
                    replacement = full_title
                    break

        if replacement and replacement != ht:
            replacement = re.sub(r'\s*/\s*\d{1,3}$', '', replacement).strip()
            # 规范化替换文本的编号分隔符（TOC 条目中的。→.，保持正文一致）
            replacement = re.sub(r'(?<=\d)[。．](?=\s|\d|$)', '.', replacement)
            # 确保替换文本的编号后有余空格（TOC 条目可能无空格）
            replacement = re.sub(r'^(\d+(?:\.\d+)*)\s*([^\s])', r'\1 \2', replacement)
            depth = _number_depth(replacement)
            if depth > 1:
                hashes = '#' * min(depth, 6)
            elif depth == 1:
                hashes = '##'
            result.append(f'{hashes} {replacement}\n')
            matched += 1
        else:
            result.append(line)

    if matched > 0:
        print(f"📖 根据目录修正了 {matched} 个标题")
    return result
