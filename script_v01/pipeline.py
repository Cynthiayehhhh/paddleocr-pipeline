# -*- coding: utf-8 -*-
"""管道编排与主流程。"""
import os
import sys

from .preprocess import basic_clean
from .toc import parse_toc_entries, apply_toc_to_headings, find_toc_region
from .headings import (
    remove_pseudo_headings, rebuild_heading_levels,
    unify_sequence_levels, force_downgrade_unlisted,
    rebuild_magazine_levels, merge_consecutive_headings,
)
from .classifier import classify_document, extract_section_titles

# 收尾步骤
from .finishing import (
    trim_references,
    ensure_blank_before_table_captions, remove_excessive_blank_lines,
)
from .body import merge_broken_paragraphs
import re

from .utils import parse_heading


def _trim_front_matter_strict(lines: list[str]) -> list[str]:
    """严格清除前言和目录区域，只保留正文内容。

    找到 # 目录 标题后的第一个真实内容标题作为保留起点。
    不使用 find_toc_region（其扫描上限可能导致无 level-1 标题的文档误删正文）。
    """
    # 查找 # 目录 标题位置
    toc_idx = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped == '# 目录':
            toc_idx = i
            break

    if toc_idx is None:
        # 无目录标记时，尝试使用 find_toc_region 作为 fallback
        region = find_toc_region(lines)
        if not region:
            return lines
        result = ['\n']
        result.extend(lines[region['end']:])
        return result

    # 从 # 目录 之后扫描，找到第一个真实内容标题
    start_idx = toc_idx + 1
    for i in range(start_idx, len(lines)):
        h = parse_heading(lines[i])
        if h and h.text.strip() not in ('', '目录') and not re.match(r'^[^\u4e00-\u9fff]{1,10}$', h.text):
            # 找到第一个非伪标题的 heading → 保留从此处开始的内容
            result = ['\n']
            result.extend(lines[i:])
            print(f"📐 目录区域修剪：保留第 {i} 行起的正文内容")
            return result

    # 如果没有找到真实标题，返回原内容
    return lines


def remove_duplicate_toc_regions(lines: list[str]) -> list[str]:
    regions = []
    scan_start = 0
    while scan_start < len(lines):
        region = find_toc_region(lines[scan_start:])
        if not region:
            break
        region = {**region, 'start': region['start'] + scan_start,
                  'end': region['end'] + scan_start}
        regions.append(region)
        scan_start = region['end']
    if len(regions) <= 1:
        return lines
    to_remove = set()
    for region in regions[1:]:
        to_remove.update(range(region['start'], region['end']))
    result = [line for i, line in enumerate(lines) if i not in to_remove]
    print(f"🗑️  删除了 {len(to_remove)} 行重复目录区域内容")
    return result


def process_file(input_path: str, output_path: str):
    if not os.path.exists(input_path):
        print(f"❌ 文件不存在：{input_path}")
        sys.exit(1)

    with open(input_path, 'r', encoding='utf-8') as f:
        raw_md = f.read()

    print(f"📄 输入文件：{os.path.basename(input_path)}")
    print(f"📏 原始字符数：{len(raw_md)}")

    # ── 步骤1：基础清洗（复用原脚本成熟逻辑）──
    lines = basic_clean(raw_md)
    print(f"🔧 基础清洗后行数：{len(lines)}")

    # ── 步骤2：目录提取 ──
    toc_entries = parse_toc_entries(lines)
    print(f"📖 提取到 {len(toc_entries)} 个目录条目")

    # 若目录为 plaintext 且没有 # 目录 标记，补入以便后续 trim_front_matter 识别
    region = find_toc_region(lines)
    if region and region['mode'] == 'plaintext':
        insert_idx = region['start']
        # 避免重复插入
        if not any(l.strip() == '# 目录' for l in lines[max(0, insert_idx-2):insert_idx+2]):
            lines.insert(insert_idx, '# 目录\n')
            lines.insert(insert_idx + 1, '\n')
            # 修正 toc_entries 的索引偏移
            toc_entries = parse_toc_entries(lines)

    # ── 步骤2.5：文档类型分类 ──
    doc_type = classify_document(lines, toc_entries)
    print(f"📚 文档类型：{doc_type}")

    if doc_type == 'magazine':
        # ===== 杂志/论文集管道 =====
        section_titles = extract_section_titles(lines)
        print(f"📰 提取到 {len(section_titles)} 个板块标题")

        # 步骤3：目录字段匹配（仅用于板块标题修正）
        lines = apply_toc_to_headings(lines, toc_entries)

        # 步骤4：删除伪标题
        lines = remove_pseudo_headings(lines)

        # 步骤5：杂志层级重建（基于序号形式自推断）
        lines = rebuild_magazine_levels(lines, section_titles)

        # 步骤6：强制降级辅助内容（参考文献、案例、专栏等）
        # magazine 管道中不升级不在目录中的文章标题（保持 # 级别）
        lines = force_downgrade_unlisted(lines, toc_entries, upgrade_unlisted=False)

        # 步骤7：合并连续同级标题
        lines = merge_consecutive_headings(lines)

    else:
        # ===== 教材管道（原逻辑） =====
        # 步骤3：目录字段匹配重构层级
        lines = apply_toc_to_headings(lines, toc_entries)

        # 步骤4：删除伪标题
        lines = remove_pseudo_headings(lines)

        # 步骤5：重建标题层级
        lines = rebuild_heading_levels(lines, toc_entries)

        # 步骤6：统一序列层级
        lines = unify_sequence_levels(lines)

        # 步骤7：强制降级未被目录提及的结构
        lines = force_downgrade_unlisted(lines, toc_entries)

        # 步骤8：合并连续同级标题
        lines = merge_consecutive_headings(lines)

    # ── 步骤9：删除重复目录 ──
    lines = remove_duplicate_toc_regions(lines)

    # ── 步骤10：收尾处理（复用原脚本）──
    lines = _trim_front_matter_strict(lines)
    if doc_type != 'magazine':
        lines = trim_references(lines)
    lines = merge_broken_paragraphs(lines)
    lines = ensure_blank_before_table_captions(lines)
    lines = remove_excessive_blank_lines(lines)

    # ── 步骤11：去除标题页码粘连（杂志类常见）──
    from .strip_pages import _strip_leading_page_numbers_from_lines
    lines, strip_count = _strip_leading_page_numbers_from_lines(lines)
    if strip_count > 0:
        print(f"🔢 去除 {strip_count} 个标题页码粘连")

    with open(output_path, 'w', encoding='utf-8') as f:
        f.writelines(lines)

    print(f"✅ 清理完成，输出文件：{output_path}")
    print(f"📏 输出行数：{len(lines)}")
