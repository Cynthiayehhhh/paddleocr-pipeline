# -*- coding: utf-8 -*-
"""从 cleaned 文件的一级/二级标题中去除开头的页码数字。

判断逻辑：
- 页码特征：3位或以上数字，在标题序列中不连续（间隔>5）。
- 序号特征：1-2位，连续递增（间隔≈1）。
"""
import os
import re
import glob


def _strip_leading_page_numbers_from_lines(lines: list[str]) -> tuple[list[str], int]:
    """从 lines 中去除一级/二级标题的开头页码数字。

    返回 (新 lines, 去除的页码数量)。
    """
    # 提取所有 # 和 ## 标题的索引和文本
    heading_indices = []
    heading_texts = []
    for i, line in enumerate(lines):
        m = re.match(r'^(#{1,2})\s+(.*)$', line.strip())
        if m:
            heading_indices.append(i)
            heading_texts.append(m.group(2).strip())

    # 收集以3位或以上数字开头的标题
    indexed_nums = []
    for i, text in enumerate(heading_texts):
        m = re.match(r'^(\d{3,})\s+', text)
        if m:
            indexed_nums.append((i, int(m.group(1))))

    if len(indexed_nums) < 2:
        return lines, 0

    # 检查数字的连续性
    nums = [n for _, n in indexed_nums]
    gaps = [nums[i + 1] - nums[i] for i in range(len(nums) - 1)]
    avg_gap = sum(gaps) / len(gaps)

    # 判定为页码的条件：
    # 1. 平均间隔 > 3（页码通常不连续），或
    # 2. 超过一半的间隔 > 2（大多数不连续）
    is_page_numbers = avg_gap > 3 or (sum(1 for g in gaps if g > 2) / len(gaps) > 0.5)

    if is_page_numbers and not all(g == 1 for g in gaps):
        new_lines = list(lines)
        for idx, _ in indexed_nums:
            line_idx = heading_indices[idx]
            hashes = re.match(r'^(#{1,2})', new_lines[line_idx].strip()).group(1)
            new_text = re.sub(r'^\d{3,}\s+', '', heading_texts[idx])
            new_lines[line_idx] = f'{hashes} {new_text}\n'
        return new_lines, len(indexed_nums)

    return lines, 0


def _strip_leading_page_numbers_from_file(filepath: str) -> int:
    """从单个 cleaned 文件中去除一级/二级标题的开头页码数字。

    返回去除的页码数量。
    """
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    new_lines, count = _strip_leading_page_numbers_from_lines(lines)
    if count > 0:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.writelines(new_lines)
    return count


def batch_strip(cleaned_dir: str) -> None:
    """批量处理目录下所有 cleaned 文件的页码粘连。"""
    files = sorted(glob.glob(os.path.join(cleaned_dir, '*_cleaned.md')))
    print(f"\n🔍 开始去除页码粘连，共 {len(files)} 个文件\n{'=' * 50}")

    total = 0
    for fpath in files:
        count = _strip_leading_page_numbers_from_file(fpath)
        fname = os.path.basename(fpath)
        if count > 0:
            print(f"  🔢 {fname}：去除 {count} 个开头页码数字")
            total += count
        else:
            print(f"  ✅ {fname}：无页码粘连")

    print(f"\n{'=' * 50}")
    print(f"处理完成，共去除 {total} 个页码数字")
