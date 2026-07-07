# -*- coding: utf-8 -*-
"""目录-正文标题比对检查模块。

功能：根据原始 OCR 中的目录页，检查清洗后正文中的标题是否完整、一致。
策略：先识别目录最深等级，正文只抽取不超过该等级的标题进行比对。
支持单文件检查和批量检查（输出合并报告）。
"""
import os
import re
from datetime import datetime
from difflib import SequenceMatcher

from .toc import parse_toc_entries
from .utils import parse_heading, extract_clean_title


def _basic_clean_for_toc(raw_md: str) -> list[str]:
    """对原始 OCR 文本进行最小化清洗，仅用于目录提取。"""
    lines = raw_md.splitlines()
    return [line.strip() for line in lines if line.strip()]


def _toc_depth(text: str) -> int:
    """计算目录条目标题的层级深度。1.2 → 2, 1.2.1 → 3, 第1章 → 1。
    未知格式返回 1（而非 0），确保所有目录条目都参与正文抽取。
    结构化前缀（如"原理 R101"、"Section A1"）返回 2。"""
    m = re.match(r'^(\d+(?:[.．。]\d+)*)', text)
    if m:
        prefix = m.group(1)
        depth = prefix.count('.') + prefix.count('。') + prefix.count('．') + 1
        remaining = text[m.end():].lstrip()
        if remaining and remaining[0] in '.．。':
            depth += 1
        return min(depth, 6)
    if re.match(r'^第[一二三四五六七八九十\d]+章', text):
        return 1
    # 通用结构化前缀：非数字单词 + 大写字母 + 数字（如 原理 R101、Section A1）
    if re.match(r'^\S+\s+[A-Z]\d+', text):
        return 2
    return 1  # 未知格式默认为 1 级，确保参与比对


# 辅助性目录条目不参与对比
_SKIP_TOC_KEYWORDS = {
    '目录', '总序', '前言', '后记', '序', '参考文献', '参考⽂献',
    '附录', '索引', '图表索引', '表索引', '图索引', 'CONTENTS', 'Contents',
}


def _is_auxiliary_toc_entry(clean_text: str) -> bool:
    """判断目录条目是否为辅助性内容，不参与对比。"""
    return any(kw in clean_text for kw in _SKIP_TOC_KEYWORDS)


def extract_toc_titles(raw_md: str) -> tuple[list[tuple[str, str, int]], int]:
    """从原始 OCR 文本中提取目录标题，并计算目录最深等级。"""
    lines = _basic_clean_for_toc(raw_md)
    entries = parse_toc_entries(lines)
    result = []
    max_depth = 0
    for full_title, clean_text in entries:
        if _is_auxiliary_toc_entry(clean_text):
            continue
        depth = _toc_depth(full_title)
        result.append((full_title, clean_text, depth))
        if depth > max_depth:
            max_depth = depth
    return result, max_depth


def extract_body_titles(cleaned_path: str, max_level: int | None = None) -> list[tuple[int, str, str]]:
    """从 cleaned 文件中提取正文标题。
    返回 [(level, full_text, clean_text), ...]
    """
    with open(cleaned_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    result = []
    for line in lines:
        h = parse_heading(line)
        if h:
            if max_level is not None and h.level > max_level:
                continue
            clean = extract_clean_title(h.text)
            if clean:
                result.append((h.level, h.text, clean))
    return result


def _sim(a: str, b: str) -> float:
    """计算两个字符串的相似度（0~1）。"""
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def compare_titles(
    toc_entries: list[tuple[str, str, int]],
    body_titles: list[tuple[int, str, str]],
    threshold: float = 0.65,
) -> tuple:
    """比对目录标题和正文标题。

    返回四元组：
    - matched: [(toc_clean, body_level, body_full), ...]
    - missing: [(toc_full, toc_clean, toc_depth), ...]
    - extra:   [(level, full_text, clean_text), ...]
    - fuzzy:   [(toc_clean, body_full, sim), ...]
    """
    body_cleans = [clean for _, _, clean in body_titles]
    body_matched_indices = set()

    matched = []
    missing = []
    fuzzy = []

    for toc_full, toc_clean, toc_depth in toc_entries:
        if not toc_clean:
            continue

        # 1. 完全匹配
        if toc_clean in body_cleans:
            idx = body_cleans.index(toc_clean)
            level, full_text, _ = body_titles[idx]
            matched.append((toc_clean, level, full_text))
            body_matched_indices.add(idx)
            continue

        # 2. 模糊匹配
        best_sim = 0.0
        best_idx = -1
        for idx, (_, _, body_clean) in enumerate(body_titles):
            if idx in body_matched_indices:
                continue
            sim = _sim(toc_clean, body_clean)
            if sim > best_sim:
                best_sim = sim
                best_idx = idx

        if best_sim >= threshold:
            level, full_text, body_clean = body_titles[best_idx]
            fuzzy.append((toc_clean, full_text, best_sim))
            body_matched_indices.add(best_idx)
        else:
            missing.append((toc_full, toc_clean, toc_depth))

    # 多余的正文标题
    extra = []
    fuzzy_body_cleans = {extract_clean_title(bf) for _, bf, _ in fuzzy}
    matched_body_cleans = {tc for tc, _, _ in matched}
    for idx, (level, full_text, clean_text) in enumerate(body_titles):
        if idx in body_matched_indices:
            continue
        if clean_text in matched_body_cleans or clean_text in fuzzy_body_cleans:
            continue
        extra.append((level, full_text, clean_text))

    return matched, missing, extra, fuzzy


def generate_single_report(
    filename: str,
    toc_entries: list,
    body_titles: list,
    matched: list,
    missing: list,
    extra: list,
    fuzzy: list,
    max_toc_level: int,
    output_path: str,
) -> None:
    """生成单文件的 .md 格式比对报告。"""
    lines = []
    lines.append(f'# 目录-正文标题比对报告：{filename}')
    lines.append('')
    lines.append('> 本报告由 `script_v01.checker` 自动生成')
    lines.append('>')
    lines.append(f'> 目录最深等级：**{max_toc_level}**（正文只抽取 ≤{max_toc_level} 级的标题进行比对）')
    lines.append('>')
    lines.append('> 检查逻辑：去掉编号前缀后比对纯文本，完全匹配视为正确；')
    lines.append('> 目录中有但正文无的标记为"缺失"；正文有但目录无的标记为"多余"；')
    lines.append('> 相似度≥65%但不完全匹配的标记为"需人工比对"。')
    lines.append('')

    # 统计摘要
    lines.append('## 统计摘要')
    lines.append('')
    lines.append(f'| 指标 | 数量 |')
    lines.append(f'|------|------|')
    lines.append(f'| 目录标题总数 | {len(toc_entries)} |')
    lines.append(f'| 正文标题总数（≤{max_toc_level}级） | {len(body_titles)} |')
    lines.append(f'| 完全匹配 | {len(matched)} |')
    lines.append(f'| 疑似缺失 | {len(missing)} |')
    lines.append(f'| 疑似多余 | {len(extra)} |')
    lines.append(f'| 需人工比对 | {len(fuzzy)} |')
    lines.append('')

    # 缺失
    if missing:
        lines.append('## 一、疑似缺失标题')
        lines.append('')
        lines.append('以下标题在目录中存在，但在正文中未找到匹配。')
        lines.append('**可能原因**：OCR 识别遗漏、标题被误删、或标题文本差异过大。')
        lines.append('')
        for toc_full, toc_clean, toc_depth in missing:
            depth_mark = '▸' * toc_depth if toc_depth > 0 else '▸'
            lines.append(f'- {depth_mark} **{toc_full}**')
            if toc_clean != toc_full:
                lines.append(f'  （清理后：{toc_clean}）')
        lines.append('')

    # 多余
    if extra:
        lines.append('## 二、疑似多余标题')
        lines.append('')
        lines.append('以下标题在正文中存在（≤目录最深等级），但在目录中未找到匹配。')
        lines.append('**可能原因**：OCR 误识别为标题、新增内容未在目录中体现、或目录提取不完整。')
        lines.append('')
        for level, full_text, clean_text in extra:
            prefix = '#' * level
            lines.append(f'- `{prefix} {full_text}`')
        lines.append('')

    # 模糊
    if fuzzy:
        lines.append('## 三、需人工比对')
        lines.append('')
        lines.append('以下目录标题与正文标题相似度较高，但不完全一致，请人工确认。')
        lines.append('')
        for toc_clean, body_full, sim in fuzzy:
            lines.append(f'- 目录：{toc_clean}')
            lines.append(f'- 正文：{body_full}')
            lines.append(f'- 相似度：**{sim:.1%}**')
            lines.append('')

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
        f.write('\n')

    print(f"📋 比对报告已生成：{output_path}")


def _write_book_section(
    lines: list[str],
    idx: int,
    book_name: str,
    missing: list,
    extra: list,
    fuzzy: list,
) -> None:
    """向合并报告中写入一本书的比对结果表格。"""
    lines.append(f'# {idx}. {book_name}')
    lines.append('')

    total_issues = len(missing) + len(extra) + len(fuzzy)
    if total_issues == 0:
        lines.append('✅ 目录与正文标题完全一致')
        lines.append('')
        return

    lines.append(f'共 **{total_issues}** 个条目需人工确认')
    lines.append('')
    lines.append('| 错误原因 | 目录标题 | 正文标题 | 确认 |')
    lines.append('|----------|----------|----------|------|')

    for toc_full, toc_clean, _ in missing:
        toc_display = toc_full if toc_full == toc_clean else f'{toc_full}（{toc_clean}）'
        lines.append(f'| 疑似缺失 | {toc_display} | — | |')

    for level, full_text, clean_text in extra:
        prefix = '#' * level
        lines.append(f'| 疑似多余 | — | `{prefix} {full_text}` | |')

    for toc_clean, body_full, sim in fuzzy:
        lines.append(f'| 需人工比对（{sim:.0%}） | {toc_clean} | `{body_full}` | |')

    lines.append('')


def generate_batch_report(
    results: list[dict],
    output_path: str,
) -> None:
    """生成合并的 .md 格式批量比对报告。

    Args:
        results: 每个文件的结果字典列表
        output_path: 报告输出路径
    """
    lines = []
    lines.append(f'> 目录-正文标题比对批量报告')
    lines.append(f'> 生成时间：{datetime.now().strftime("%Y-%m-%d %H:%M")}')
    lines.append('>')

    total_files = len(results)
    issue_files = sum(1 for r in results if r['has_issues'])
    total_issues = sum(r['issue_count'] for r in results)

    lines.append(f'> 共检查 **{total_files}** 个文件，')
    lines.append(f'> **{issue_files}** 个文件存在差异，')
    lines.append(f'> 共 **{total_issues}** 个条目需人工确认')
    lines.append('')
    lines.append('> 说明：正文标题只抽取不超过目录最深等级的标题进行比对')
    lines.append('')

    for i, r in enumerate(results, 1):
        _write_book_section(
            lines, i, r['book_name'],
            r['missing'], r['extra'], r['fuzzy'],
        )

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
        f.write('\n')

    print(f"📋 批量比对报告已生成：{output_path}")


def check_file(
    raw_path: str,
    cleaned_path: str,
    report_dir: str,
    generate_single: bool = True,
) -> dict | None:
    """检查单个文件。

    Args:
        generate_single: 是否生成单文件报告。

    返回结果字典（包含比对数据）或 None（未提取到目录）。
    """
    filename = os.path.basename(raw_path)
    book_name = filename.replace('.md', '')

    with open(raw_path, 'r', encoding='utf-8') as f:
        raw = f.read()

    toc_entries, max_toc_level = extract_toc_titles(raw)
    # 如果目录最深等级是 1（杂志、论丛类，目录只列文章标题），正文提取到 1 + 3 = 4 级
    # 这样目录中的一级板块标题（理论探索、实践前沿）不会漏检，因为正文对应的层级一定 ≤ 4
    effective_max_level = max_toc_level
    if max_toc_level == 1:
        effective_max_level = 4
    body_titles = extract_body_titles(cleaned_path, max_level=effective_max_level)

    if not toc_entries:
        print(f"⚠️ {filename}：未提取到目录条目，跳过检查")
        return None

    matched, missing, extra, fuzzy = compare_titles(toc_entries, body_titles)

    # 只保留合理层级的疑似多余标题：
    # - 教材（目录≥2级）：正文3级及以下属于正常结构，只报告1-2级
    # - 杂志（目录=1级）：正文2级及以下（文章内部小节）是正常结构，只报告1级
    max_extra_level = min(max_toc_level, 2)
    extra_l12 = [(level, full_text, clean_text) for level, full_text, clean_text in extra if level <= max_extra_level]

    # 加载已确认条目并过滤
    from .approved import load_approved, is_approved
    approved = load_approved(report_dir)

    missing = [(f, c, d) for f, c, d in missing
               if not is_approved(approved, filename, 'missing', c)]
    extra_l12 = [(l, f, c) for l, f, c in extra_l12
                 if not is_approved(approved, filename, 'extra', f)]
    fuzzy = [(tc, bf, s) for tc, bf, s in fuzzy
             if not is_approved(approved, filename, 'fuzzy', tc)]

    result = {
        'book_name': book_name,
        'filename': filename,
        'toc_entries': toc_entries,
        'body_titles': body_titles,
        'matched': matched,
        'missing': missing,
        'extra': extra_l12,
        'fuzzy': fuzzy,
        'max_toc_level': max_toc_level,
        'has_issues': bool(missing or extra_l12 or fuzzy),
        'issue_count': len(missing) + len(extra_l12) + len(fuzzy),
    }

    if generate_single and result['has_issues']:
        report_name = filename.replace('.md', '_check_report.md')
        report_path = os.path.join(report_dir, report_name)
        os.makedirs(report_dir, exist_ok=True)
        generate_single_report(
            filename, toc_entries, body_titles,
            matched, missing, extra, fuzzy, max_toc_level, report_path,
        )

    if result['has_issues']:
        print(f"  ⚠️ {filename}：{result['issue_count']} 个条目需人工确认")
    else:
        print(f"  ✅ {filename}：目录与正文标题完全一致 ({len(matched)}/{len(toc_entries)})")

    return result


def batch_check(
    src_dir: str,
    cleaned_dir: str,
    report_dir: str,
    batch_report_name: str = 'batch_check_report.md',
    generate_single: bool = False,
) -> str | None:
    """批量检查目录下的所有文件，生成合并报告。

    Args:
        generate_single: 是否同时生成单文件报告。

    返回合并报告路径或 None。
    """
    import glob

    results = []
    files = sorted(glob.glob(os.path.join(src_dir, '*.md')))

    print(f"\n🔍 开始批量检查，共 {len(files)} 个文件\n{'='*50}")

    for fpath in files:
        fname = os.path.basename(fpath)
        cleaned_name = fname.replace('.md', '_cleaned.md')
        cleaned_path = os.path.join(cleaned_dir, cleaned_name)

        if not os.path.exists(cleaned_path):
            print(f"  ⚠️ {fname}：未找到对应的 cleaned 文件，跳过")
            continue

        result = check_file(fpath, cleaned_path, report_dir, generate_single=generate_single)
        if result:
            results.append(result)

    print(f"\n{'='*50}")

    if not results:
        print("没有成功检查的文件")
        return None

    issue_count = sum(1 for r in results if r['has_issues'])
    print(f"检查完成：{len(files)} 个文件，{issue_count} 个文件存在差异")

    # 生成合并报告
    batch_report_path = os.path.join(report_dir, batch_report_name)
    os.makedirs(report_dir, exist_ok=True)
    generate_batch_report(results, batch_report_path)
    return batch_report_path