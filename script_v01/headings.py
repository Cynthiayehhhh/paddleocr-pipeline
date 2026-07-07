# -*- coding: utf-8 -*-
"""标题层级重构、序列统一、伪标题删除、强制降级。"""
import re
from collections import Counter

from .config import (
    CHAPTER_TITLE_RE, NUMBERED_SECTION_RE, SINGLE_NUMBER_RE,
    FULLWIDTH_SEQ_RE, HALFWIDTH_SEQ_RE, PAREN_SEQ_RE, DOT_SEQ_RE,
    PSEUDO_HEADING_RE,
)
from .utils import (
    parse_heading, is_chapter_title, extract_clean_title,
    get_sequence_pattern, is_special_section,
)


def remove_pseudo_headings(lines: list[str]) -> list[str]:
    """删除伪标题行（纯数字、空内容、无意义短文本），但保留目录标记。"""
    result = []
    # 目录标记关键词（不删除）
    TOC_MARKER_WORDS = {'目录', '目  录', 'CONTENTS', 'Contents'}
    for line in lines:
        h = parse_heading(line)
        if not h:
            result.append(line)
            continue
        text = h.text.strip()
        # 跳过目录标记
        if text in TOC_MARKER_WORDS:
            result.append(line)
            continue
        if re.match(r'^\d+$', text):
            continue
        if not text:
            continue
        if re.match(r'^[^\u4e00-\u9fff]{1,10}$', text):
            continue
        # 删除图头标题（如 图1、图1-1、图2-3 等被OCR误识别为标题的图注）
        if re.match(r'^图\d+', text):
            continue
        result.append(line)
    return result


def get_correct_level(text: str, toc_entries: list[tuple[str, str]]) -> int:
    """根据文本内容和目录推断正确的逻辑层级。"""
    t = text.strip()

    # 1级：章标题（限制1-3位数字，避免年份如"2025 年"被误判）
    if re.match(r'^(第[一二三四五六七八九十\d]+章|第\d+章|^\d{1,3}\s+(?![\d)）]))', t):
        return 1

    # 2级：大节
    if re.match(r'^(\d+\.\d+|第[一二三四五六七八九十\d]+节)', t):
        return 2

    # 3级：小节
    if re.match(r'^(\d+\.\d+\.\d+)', t):
        return 3

    # 目录匹配
    for full_title, clean_text in toc_entries:
        if extract_clean_title(t) == clean_text:
            depth = _toc_depth(full_title)
            if depth:
                return depth

    # 默认：根据 PaddleOCR 给的 # 数量估算
    return 0


def _toc_depth(text: str) -> int:
    """根据目录条目标题计算层级深度。
    1.2 → 2, 1.2.1 → 3, 1. → 2, 第1章 → 1
    """
    m = re.match(r'^(\d+(?:[.．。]\d+)*)', text)
    if m:
        prefix = m.group(1)
        depth = prefix.count('.') + prefix.count('。') + prefix.count('．') + 1
        # 如果编号后紧跟着分隔符（如 `1. 标题`），说明还有一级
        remaining = text[m.end():].lstrip()
        if remaining and remaining[0] in '.．。':
            depth += 1
        return min(depth, 6)
    if re.match(r'^第[一二三四五六七八九十\d]+章', text):
        return 1
    return 0


def rebuild_heading_levels(lines: list[str], toc_entries: list[tuple[str, str]]) -> list[str]:
    """基于锚点提取与目录反推，重建标题层级。"""
    result = []
    last_level = 0
    last_parent_level = 0  # 最近一个结构性标题（非序列、非单数字点）的层级
    last_principle_level = 0  # 最近一个"原理 xxx"标题的层级（国土空间规划原理专用）
    number_cache = {}

    for line in lines:
        h = parse_heading(line)
        if not h:
            result.append(line)
            continue

        text = h.text.strip()
        cur_level = h.level

        # 删除作者信息污染
        # 支持中文省略号、中点号、半角点号分隔，括号内机构名，单字作者名
        # 但跳过编号标题（如 1.1、1.2.3），避免编号分隔符 "." 被误认为作者分隔符
        if not NUMBERED_SECTION_RE.match(text) and not re.match(r'^\d+[.．]\s', text):
            text = re.sub(r'\s*[…·.]+\s*[\u4e00-\u9fff\w（）()]{1,20}(?:\s+[\u4e00-\u9fff\w（）()]{1,20})*$', '', text).strip()
        if not text:
            continue

        # 辅助内容强制降级（参考文献、续表、封面、作者简介、摘要等）
        if _is_auxiliary_heading(text):
            target = min(h.level + 1, 6)
            if target <= 3:
                target = 4
            result.append(f'{"#" * target} {text}\n')
            continue

        # 场景1：章标题
        if is_chapter_title(text):
            last_level = 0
            last_parent_level = 1
            last_principle_level = 0
            number_cache.clear()
            m = re.match(r'^(\d+)', text)
            if m:
                number_cache[m.group(1)] = 1
            result.append(f'# {text}\n')
            last_level = 1
            continue

        # 场景1.5：原理 Rxxx / Oxxx / Yxxx / Txxx / Gxxx 等标题
        if re.match(r'^原理\s+[A-Z]\d+', text):
            result.append(f'## {text}\n')
            last_level = 2
            last_parent_level = 2
            last_principle_level = 2
            continue

        # 场景2：多级编号（如 1.2.3）
        num_m = NUMBERED_SECTION_RE.match(text)
        if num_m:
            num = num_m.group(1)
            parts = num.split('.')
            depth = min(len(parts), 6)  # 1.2 → 2, 1.2.1 → 3
            if len(parts) > 1:
                parent = '.'.join(parts[:-1])
                if parent in number_cache:
                    depth = number_cache[parent] + 1
            result.append(f'{"#" * depth} {text}\n')
            last_level = depth
            last_parent_level = depth
            number_cache[num] = depth
            continue

        # 场景3：单数字+点（如 1. 绪论）
        single_m = SINGLE_NUMBER_RE.match(text)
        if single_m:
            if last_principle_level > 0:
                target = min(last_principle_level + 1, 6)
            elif last_parent_level >= 3:
                target = min(last_parent_level + 1, 6)
            else:
                target = 2
            result.append(f'{"#" * target} {text}\n')
            last_level = target
            # 更新 last_parent_level，使后续序列标题能正确推断层级
            if target >= 2:
                last_parent_level = target
            # 不缓存单数字编号到 number_cache，避免污染多级编号的父节点查找
            continue

        # 场景4：序列编号（1）、(1)、（1）
        seq_pat, seq_num = get_sequence_pattern(text)
        if seq_pat and last_parent_level > 0:
            target = min(last_parent_level + 1, 6)
            result.append(f'{"#" * target} {text}\n')
            last_level = target
            continue

        # 场景5：通用修正（过深的标题）
        if last_level > 0 and cur_level > last_level + 1:
            target = last_level + 1
            result.append(f'{"#" * target} {text}\n')
            last_level = target
            continue

        # 默认保持
        result.append(f'{"#" * cur_level} {text}\n')
        if not is_special_section(text):
            last_level = cur_level
            last_parent_level = cur_level

    return result


def rebuild_magazine_levels(lines: list[str], section_titles: list[tuple[str, int]]) -> list[str]:
    """杂志/论文集层级重建。

    基于序号形式直接映射层级，跟踪父标题动态推断：
    - 板块标题（从目录提取）：保持目录中的相对层级
    - 无序号文章标题：level 1（文章为正文最高级）
    - 一、二、三...：level 2
    - 1. 2. 3.：level 3
    - （1）（2）（3）/ ①②③：父层级 + 1（最少 4）
    - 多级编号（1.1, 1.1.1）：按编号深度映射
    - 1）2）：父层级 + 1（最少 3）
    - 辅助内容（参考文献、案例、专栏等）：强制降级到四级以下
    """
    section_map = {t: lvl for t, lvl in section_titles}

    CHINESE_NUM_RE = re.compile(r'^[一二三四五六七八九十]+[、．.]')
    ARABIC_NUM_RE = re.compile(r'^\d+[.．]\s')
    PAREN_NUM_RE = re.compile(r'^（\d+）')
    CIRCLE_NUM_RE = re.compile(r'^[①②③④⑤⑥⑦⑧⑨⑩]')
    PAREN_SEQ_RE = re.compile(r'^(\d+)[)）]')  # 1）2）格式

    result = []
    last_parent_level = 0  # 跟踪最近一个结构性标题的层级

    for line in lines:
        h = parse_heading(line)
        if not h:
            result.append(line)
            continue

        text = h.text.strip()

        # ── 删除作者信息污染（与 rebuild_heading_levels 一致） ──
        # 支持中文省略号、中点号、半角点号分隔，括号内机构名，单字作者名
        # 但跳过编号标题（如 1.1、1.2.3），避免编号分隔符 "." 被误认为作者分隔符
        if not NUMBERED_SECTION_RE.match(text) and not re.match(r'^\d+[.．]\s', text):
            text = re.sub(r'\s*[…·.]+\s*[\u4e00-\u9fff\w（）()]{1,20}(?:\s+[\u4e00-\u9fff\w（）()]{1,20})*$', '', text).strip()
        if not text:
            continue

        # ── 辅助内容强制降级 ──
        if _is_auxiliary_heading(text):
            target = min(h.level + 1, 6)
            if target <= 3:
                target = 4
            result.append(f'{"#" * target} {text}\n')
            continue

        # 1. 板块标题：保持目录中的相对层级
        if text in section_map:
            target = max(2, section_map[text])
            result.append(f'{"#" * target} {text}\n')
            last_parent_level = target
            continue

        # 2. 多级编号（如 1.1, 1.1.1, 2.2.3.4）
        num_m = NUMBERED_SECTION_RE.match(text)
        if num_m:
            num = num_m.group(1)
            depth = num.count('.') + 1
            target = min(depth, 6)
            result.append(f'{"#" * target} {text}\n')
            last_parent_level = target
            continue

        # 3. 按序号形式映射（文章标题为一级，逐级下降）
        is_seq = False
        if PAREN_NUM_RE.match(text) or CIRCLE_NUM_RE.match(text):
            # （1）/ ①：父层级 + 1，最少 4
            target = max(last_parent_level + 1, 4) if last_parent_level > 0 else 4
            is_seq = True
        elif PAREN_SEQ_RE.match(text):  # 1）2）格式
            # 1）：父层级 + 1，最少 3
            target = max(last_parent_level + 1, 3) if last_parent_level > 0 else 3
            is_seq = True
        elif ARABIC_NUM_RE.match(text):
            target = 3
        elif CHINESE_NUM_RE.match(text):
            target = 2
        else:
            # 无序号：文章标题（一级）
            target = 1

        result.append(f'{"#" * target} {text}\n')
        # 序列标题（1）、1）等）不更新 last_parent_level，避免同级序列互相作为父标题
        if target >= 2 and not is_seq:
            last_parent_level = target

    return result


def merge_consecutive_headings(lines: list[str]) -> list[str]:
    """合并连续出现的同级标题，用空格连接。

    适用场景：
    - 篇标题 + 副标题（如 `# 第一篇` + `# 国土空间规划体系`）
    - 中英双语标题（如 `# 中文标题` + `# English Title`）

    合并条件：
    1. 连续两行都是 heading
    2. 层级相同
    3. 中间最多隔 2 个空行
    4. 第二行不包含编号前缀（避免合并目录中的连续条目）
    """
    result = []
    i = 0
    merged_count = 0

    # 编号前缀正则：第X章、X 、X.、X）、（X）、① 等
    # 注：\d+\s 匹配 "1 标题" 等数字开头+空格的文章标题，避免被合并
    number_prefix_re = re.compile(
        r'^(?:第[一二三四五六七八九十\d]+章|第\d+章|\d+\s|\d+[.．。]\s|\d+[)）]|（\d+）|[①②③④⑤⑥⑦⑧⑨⑩])'
    )

    while i < len(lines):
        line = lines[i]
        h1 = parse_heading(line)
        if not h1:
            result.append(line)
            i += 1
            continue

        # 向后扫描，跳过最多 2 个空行
        j = i + 1
        blank_count = 0
        while j < len(lines) and blank_count <= 2:
            if lines[j].strip() == '':
                blank_count += 1
                j += 1
                continue
            h2 = parse_heading(lines[j])
            if h2 and h2.level == h1.level and not number_prefix_re.match(h2.text.strip()):
                # 合并两行：用空格连接文本
                merged_text = f'{h1.text.strip()} {h2.text.strip()}'
                result.append(f'{"#" * h1.level} {merged_text}\n')
                # 跳过中间的空行和第二行
                i = j + 1
                merged_count += 1
                break
            else:
                result.append(line)
                i += 1
                break
        else:
            result.append(line)
            i += 1

    if merged_count > 0:
        print(f"🔗 合并了 {merged_count} 处连续同级标题")
    return result


def unify_sequence_levels(lines: list[str]) -> list[str]:
    """统一连续同类型编号标题的层级。"""
    result = list(lines)

    i = 0
    while i < len(result):
        h = parse_heading(result[i])
        if not h:
            i += 1
            continue

        seq_pat, seq_num = get_sequence_pattern(h.text)
        if not seq_pat:
            i += 1
            continue

        # 向前找父标题
        prev_level = 0
        for j in range(i - 1, -1, -1):
            prev_h = parse_heading(result[j])
            if prev_h and not is_special_section(prev_h.text):
                prev_level = prev_h.level
                break

        # 收集连续同类型序列
        seq_levels = [h.level]
        seq_indices = [i]
        k = i + 1
        while k < len(result):
            next_h = parse_heading(result[k])
            if not next_h:
                k += 1
                continue
            next_pat, next_num = get_sequence_pattern(next_h.text)
            if next_pat == seq_pat and next_num == seq_num + 1:
                seq_levels.append(next_h.level)
                seq_indices.append(k)
                seq_num = next_num
                k += 1
                continue
            break

        if len(seq_indices) < 2:
            i = k
            continue

        target_level = Counter(seq_levels).most_common(1)[0][0]
        if prev_level > 0 and target_level > prev_level + 1:
            target_level = prev_level + 1

        for idx in seq_indices:
            h = parse_heading(result[idx])
            result[idx] = f'{"#" * target_level} {h.text}\n'

        i = k

    return result


def _is_auxiliary_heading(text: str) -> bool:
    """判断是否为辅助性标题（参考文献、思考题、案例、专栏、本章要点、图片来源、前言、后记等）。"""
    # 辅助关键词：出现在标题任何位置即视为辅助内容
    aux_keywords = (
        '参考文献', '参考⽂献', '思考题', '案例', '专栏', '本章要点',
        '本章小结', '课后习题', '注释', '本章总结',
        '总序', '前言', '后记', '序', '附录',
        '图片来源', '图来源', '表来源', '资料来源', '图片引自',
        '续表', '封面', '作者简介', '摘要',
    )
    return any(kw in text for kw in aux_keywords)


def force_downgrade_unlisted(lines: list[str], toc_entries: list[tuple[str, str]], *, upgrade_unlisted: bool = True) -> list[str]:
    """将未被目录提及的标题强制降级到目录最低级别以下一级。

    同时对辅助性标题（参考文献、思考题、案例、专栏、本章要点等）
    无论是否在目录中，都强制降级。

    Args:
        upgrade_unlisted: 是否将不在目录中的低级别标题升级到 max_allowed。
            对于杂志/论文集管道应设为 False，避免文章标题被升级。
    """
    # 计算目录中的最低级别
    toc_levels = []
    for full_title, _ in toc_entries:
        depth = _toc_depth(full_title)
        if depth:
            toc_levels.append(depth)

    if toc_levels:
        min_toc_level = max(toc_levels)
        max_allowed = min(min_toc_level + 1, 6)
    else:
        # 无目录时，使用一个默认的较深级别
        max_allowed = 4

    print(f"📉 TOC 最深级别: {max(toc_levels) if toc_levels else 'N/A'}, 允许级别: {max_allowed}")

    result = []
    for line in lines:
        h = parse_heading(line)
        if not h:
            result.append(line)
            continue

        text = h.text.strip()
        clean = extract_clean_title(text)

        # ── 辅助性标题：强制降级（无视目录状态） ──
        if _is_auxiliary_heading(text):
            target = min(h.level + 1, max_allowed)
            # 辅助标题至少降级到四级以下
            if target <= 3:
                target = 4
            result.append(f'{"#" * target} {text}\n')
            continue

        # 检查是否在目录中
        in_toc = any(clean == ct for _, ct in toc_entries)
        if in_toc:
            result.append(line)
            continue

        # 章标题不降级
        if is_chapter_title(text):
            result.append(line)
            continue

        # 序列标题处理（但排除单数字+点格式，如 `1. 标题`）
        seq_pat, seq_num = get_sequence_pattern(text)
        if seq_pat and seq_pat != DOT_SEQ_RE:
            # 教材类中，不在目录的序列标题若 level < max_allowed，升级到 max_allowed
            # 避免低级别序列标题在检查器中被误判为"疑似多余"
            if upgrade_unlisted and h.level < max_allowed:
                result.append(f'{"#" * max_allowed} {text}\n')
            else:
                result.append(line)
            continue

        # 多级编号不降级（但 1. / 1）格式除外——跳过 NUMBERED_SECTION_RE 检查，
        # 让它们落入"其他标题"的降级逻辑）
        numbered_m = NUMBERED_SECTION_RE.match(text)
        if numbered_m:
            num_part = numbered_m.group(1)
            if '.' in num_part or '．' in num_part or '。' in num_part:
                result.append(line)
                continue

        # 其他标题强制降级（ magazine 管道中不升级）
        if h.level > max_allowed:
            result.append(line)
        elif upgrade_unlisted:
            result.append(f'{"#" * max_allowed} {text}\n')
        else:
            result.append(line)

    return result
