# -*- coding: utf-8 -*-
"""标题连续性检查模块。

从清洗后的 Markdown 中提取一级和二级标题，检查编号是否连续：
- 一级标题：应连续编号（1,2,3... 或 一,二,三...）
- 二级标题：在每个一级标题下应连续编号（x.1, x.2, x.3...）
"""
import os
import re
import glob
from datetime import datetime


from .config import CHINESE_NUMBERS


def _chinese_to_arabic(s: str) -> int | None:
    """中文数字转阿拉伯数字（支持一~二十五）。"""
    if s.isdigit():
        return int(s)
    if s in CHINESE_NUMBERS:
        return CHINESE_NUMBERS[s]
    # 十X
    m = re.match(r'^十([一二三四五六七八九])$', s)
    if m:
        return 10 + CHINESE_NUMBERS.get(m.group(1), 0)
    # 二十X
    m = re.match(r'^二十([一二三四五六七八九])$', s)
    if m:
        return 20 + CHINESE_NUMBERS.get(m.group(1), 0)
    return None


def _extract_level1_number(text: str) -> tuple[str | None, int | None]:
    """提取一级标题的编号。

    返回 (type, number)：
    - ('arabic', N)  阿拉伯数字编号（如 "1 绪论" → 1）
    - ('chinese', N) 中文数字编号（如 "一、标题" → 1）
    - (None, None)   无编号
    """
    # 第X章
    m = re.match(r'^第([一二三四五六七八九十\d]+)章', text)
    if m:
        num = _chinese_to_arabic(m.group(1))
        return ('chinese', num) if num else (None, None)

    # 阿拉伯数字 + 空格/标点（限制1-3位）
    m = re.match(r'^(\d{1,3})\s*[.．、]?(?:\s+|$)', text)
    if m:
        return ('arabic', int(m.group(1)))

    # 中文数字 + 顿号/点号（如 一、二、三）
    m = re.match(r'^([一二三四五六七八九十\d]+)[、.．]\s*', text)
    if m:
        num = _chinese_to_arabic(m.group(1))
        return ('chinese', num) if num else (None, None)

    return (None, None)


def _extract_level2_number(text: str, parent_num: int) -> int | None:
    """提取二级标题的子编号，并验证父编号是否匹配。

    格式：x.y（如 1.1、1.2），x 应与 parent_num 一致。
    返回子编号 y，或 None（无法解析 / 父编号不匹配）。
    """
    # x.y 格式（半角或全角点号）
    m = re.match(r'^(\d+)[.．。](\d+)', text)
    if m:
        p_num = int(m.group(1))
        s_num = int(m.group(2))
        if p_num == parent_num:
            return s_num
    return None


def _extract_headings(filepath: str) -> list[dict]:
    """从 cleaned 文件中提取一级和二级标题。"""
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    headings = []
    for i, line in enumerate(lines):
        m = re.match(r'^(#{1,2})\s+(.*)$', line.strip())
        if m:
            headings.append({
                'level': len(m.group(1)),
                'text': m.group(2).strip(),
                'line': i + 1,
            })
    return headings


def _check_level1_continuity(level1: list[dict]) -> list[dict]:
    """检查一级标题连续性，返回问题列表。"""
    issues = []
    numbered = []

    for h in level1:
        num_type, num = _extract_level1_number(h['text'])
        if num_type and num is not None:
            numbered.append((num, h))

    if not numbered:
        return issues

    # 检查是否从1开始
    if numbered[0][0] != 1:
        issues.append({
            'type': '一级标题起始不连续',
            'expected': 1,
            'actual': numbered[0][0],
            'heading': numbered[0][1],
        })

    # 检查连续性：报告所有缺失的编号（如 4→5→8→9，报告 6、7 缺失）
    for i in range(1, len(numbered)):
        expected = numbered[i - 1][0] + 1
        actual = numbered[i][0]
        if actual > expected:
            for missing_num in range(expected, actual):
                issues.append({
                    'type': '一级标题不连续',
                    'expected': missing_num,
                    'actual': actual,
                    'prev_heading': numbered[i - 1][1],
                    'heading': numbered[i][1],
                })
        elif actual < expected:
            # 编号回退（如 5→3），只报告一次
            issues.append({
                'type': '一级标题不连续（回退）',
                'expected': expected,
                'actual': actual,
                'prev_heading': numbered[i - 1][1],
                'heading': numbered[i][1],
            })

    return issues


def _check_level2_continuity(headings: list[dict]) -> list[dict]:
    """检查二级标题在每个一级标题下的连续性。"""
    issues = []
    current_parent_num = None
    current_group = []

    for h in headings:
        if h['level'] == 1:
            # 先处理上一个一级标题下的二级标题
            if current_parent_num is not None and current_group:
                issues.extend(_check_single_group(current_parent_num, current_group))
            # 开始新的一级标题
            _, num = _extract_level1_number(h['text'])
            current_parent_num = num
            current_group = []
        elif h['level'] == 2 and current_parent_num is not None:
            current_group.append(h)

    # 处理最后一组
    if current_parent_num is not None and current_group:
        issues.extend(_check_single_group(current_parent_num, current_group))

    return issues


def _check_single_group(parent_num: int, group: list[dict]) -> list[dict]:
    """检查单个一级标题下的二级标题连续性。"""
    issues = []
    sub_numbers = []

    for h in group:
        s_num = _extract_level2_number(h['text'], parent_num)
        if s_num is not None:
            sub_numbers.append((s_num, h))

    if not sub_numbers:
        return issues

    # 检查是否从1开始
    if sub_numbers[0][0] != 1:
        issues.append({
            'type': '二级标题起始不连续',
            'parent': parent_num,
            'expected': 1,
            'actual': sub_numbers[0][0],
            'heading': sub_numbers[0][1],
        })

    # 检查连续性：报告所有缺失的编号（如 4→5→8→9，报告 6、7 缺失）
    for i in range(1, len(sub_numbers)):
        expected = sub_numbers[i - 1][0] + 1
        actual = sub_numbers[i][0]
        if actual > expected:
            for missing_num in range(expected, actual):
                issues.append({
                    'type': '二级标题不连续',
                    'parent': parent_num,
                    'expected': missing_num,
                    'actual': actual,
                    'prev_heading': sub_numbers[i - 1][1],
                    'heading': sub_numbers[i][1],
                })
        elif actual < expected:
            # 编号回退（如 5→3），只报告一次
            issues.append({
                'type': '二级标题不连续（回退）',
                'parent': parent_num,
                'expected': expected,
                'actual': actual,
                'prev_heading': sub_numbers[i - 1][1],
                'heading': sub_numbers[i][1],
            })

    return issues


def check_file(cleaned_path: str) -> dict:
    """检查单个文件的标题连续性。

    返回字典：{
        'book_name': str,
        'filename': str,
        'headings': list,
        'issues': list,
    }
    """
    filename = os.path.basename(cleaned_path)
    book_name = filename.replace('_cleaned.md', '')

    headings = _extract_headings(cleaned_path)
    level1 = [h for h in headings if h['level'] == 1]

    issues = []
    issues.extend(_check_level1_continuity(level1))
    issues.extend(_check_level2_continuity(headings))

    return {
        'book_name': book_name,
        'filename': filename,
        'headings': headings,
        'issues': issues,
    }


def _generate_report(results: list[dict], output_path: str) -> None:
    """生成连续性检查报告。"""
    lines = []
    lines.append('# 标题连续性检查报告')
    lines.append('')
    lines.append(f'> 生成时间：{datetime.now().strftime("%Y-%m-%d %H:%M")}')
    lines.append('>')
    lines.append('> 检查规则：')
    lines.append('> - 一级标题应连续编号（1, 2, 3... 或 一, 二, 三...）')
    lines.append('> - 每个一级标题下的二级标题应连续编号（x.1, x.2, x.3...）')
    lines.append('')

    total_issues = sum(len(r['issues']) for r in results)
    pass_count = sum(1 for r in results if not r['issues'])
    lines.append(f'共检查 **{len(results)}** 个文件，')
    lines.append(f'**{pass_count}** 个文件通过，')
    lines.append(f'**{total_issues}** 处不连续')
    lines.append('')

    for r in results:
        book_name = r['book_name']
        issues = r['issues']
        headings = r['headings']

        l1_count = sum(1 for h in headings if h['level'] == 1)
        l2_count = sum(1 for h in headings if h['level'] == 2)

        lines.append(f'# {book_name}')
        lines.append('')
        lines.append(f'一级标题：{l1_count} 个，二级标题：{l2_count} 个')

        if not issues:
            lines.append('')
            lines.append('✅ 标题连续性检查通过')
            lines.append('')
            continue

        lines.append(f'⚠️ 发现 **{len(issues)}** 处不连续')
        lines.append('')
        lines.append('| 问题类型 | 期望 | 实际 | 标题文本 | 行号 |')
        lines.append('|----------|------|------|----------|------|')

        for issue in issues:
            issue_type = issue['type']
            heading = issue.get('heading', issue.get('prev_heading', {}))
            text = heading.get('text', '-')
            line_no = heading.get('line', '-')

            expected = issue.get('expected', '-')
            actual = issue.get('actual', '-')
            lines.append(f'| {issue_type} | {expected} | {actual} | {text} | {line_no} |')

        lines.append('')

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
        f.write('\n')

    print(f"📋 连续性检查报告已生成：{output_path}")


def batch_check(cleaned_dir: str, report_dir: str, report_name: str = 'continuity_report.md') -> str:
    """批量检查目录下所有 cleaned 文件的标题连续性。

    返回报告路径。
    """
    files = sorted(glob.glob(os.path.join(cleaned_dir, '*_cleaned.md')))
    print(f"\n🔍 开始连续性检查，共 {len(files)} 个文件\n{'=' * 50}")

    results = []
    for fpath in files:
        result = check_file(fpath)
        results.append(result)
        if result['issues']:
            print(f"  ⚠️ {result['filename']}：{len(result['issues'])} 处不连续")
        else:
            print(f"  ✅ {result['filename']}：连续性检查通过")

    print(f"\n{'=' * 50}")

    output_path = os.path.join(report_dir, report_name)
    os.makedirs(report_dir, exist_ok=True)
    _generate_report(results, output_path)
    return output_path
