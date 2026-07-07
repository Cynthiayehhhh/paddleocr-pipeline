# -*- coding: utf-8 -*-
"""统一报告模块：合并 check + continuity 结果到一个报告。

统一表格格式：
| 问题类型 | 目标内容 | 实际内容 | 位置 | 确认 |
"""
import os
import glob
from datetime import datetime

from .checker import check_file as _check_file
from .continuity import check_file as _continuity_check_file
from .approved import load_approved, is_approved


def _continuity_key(issue: dict) -> str:
    """生成 continuity 问题的唯一 key。"""
    heading = issue.get('heading', issue.get('prev_heading', {}))
    line_no = heading.get('line', '')
    issue_type = issue['type']
    return f"{issue_type}_{line_no}"


def _generate_unified_report(
    check_results: list[dict],
    continuity_results: list[dict],
    approved: dict,
    output_path: str,
) -> None:
    """生成统一报告。"""
    lines = []
    lines.append('# 统一检查报告（目录比对 + 连续性）')
    lines.append('')
    lines.append(f'> 生成时间：{datetime.now().strftime("%Y-%m-%d %H:%M")}')
    lines.append('>')
    lines.append('> 本报告合并了两种检查结果：')
    lines.append('> - 目录-正文标题比对（疑似缺失 / 疑似多余 / 需人工比对）')
    lines.append('> - 标题连续性检查（编号是否连续）')
    lines.append('>')
    lines.append('> 在"确认"列手动添加 1 标记后，运行 `approve` 命令可保存到 approved.json')
    lines.append('')

    total_check = sum(r['issue_count'] for r in check_results)
    total_cont = sum(len(r['issues']) for r in continuity_results)
    total = total_check + total_cont
    pass_count = sum(1 for r in check_results if not r['has_issues'])
    cont_pass = sum(1 for r in continuity_results if not r['issues'])

    lines.append(f'共检查 **{len(check_results)}** 个文件')
    lines.append(f'- 目录比对：{pass_count} 个通过，{total_check} 个问题')
    lines.append(f'- 连续性：{cont_pass} 个通过，{total_cont} 个问题')
    lines.append(f'- 总计：**{total}** 个问题需人工确认')
    lines.append('')

    for cr in check_results:
        filename = cr['filename']
        book_name = cr['book_name']

        # 收集该文件的所有问题
        file_lines = []

        # Check issues
        for toc_full, toc_clean, _ in cr['missing']:
            if is_approved(approved, filename, 'missing', toc_clean):
                continue
            toc_display = toc_full if toc_full == toc_clean else f'{toc_full}（{toc_clean}）'
            file_lines.append(f'| 疑似缺失 | {toc_display} | — | — | |')

        for level, full_text, clean_text in cr['extra']:
            if is_approved(approved, filename, 'extra', full_text):
                continue
            prefix = '#' * level
            file_lines.append(f'| 疑似多余 | — | `{prefix} {full_text}` | — | |')

        for toc_clean, body_full, sim in cr['fuzzy']:
            if is_approved(approved, filename, 'fuzzy', toc_clean):
                continue
            file_lines.append(f'| 需人工比对（{sim:.0%}） | {toc_clean} | `{body_full}` | — | |')

        # Continuity issues
        cleaned_filename = filename.replace('.md', '_cleaned.md')
        cont_result = next((r for r in continuity_results if r['filename'] == cleaned_filename), None)
        if cont_result:
            for issue in cont_result['issues']:
                key = _continuity_key(issue)
                if is_approved(approved, filename, 'continuity', key):
                    continue
                issue_type = issue['type']
                expected = issue.get('expected', '-')
                actual = issue.get('actual', '-')
                heading = issue.get('heading', issue.get('prev_heading', {}))
                text = heading.get('text', '-')
                line_no = heading.get('line', '-')
                pos = f'行{line_no}：{text}'
                file_lines.append(f'| {issue_type} | 期望 {expected} | 实际 {actual} | {pos} | |')

        if not file_lines:
            continue

        lines.append(f'## {book_name}')
        lines.append('')
        lines.append('| 问题类型 | 目标内容 | 实际内容 | 位置 | 确认 |')
        lines.append('|----------|----------|----------|------|------|')
        lines.extend(file_lines)
        lines.append('')

    if not any(l.startswith('|') for l in lines):
        lines.append('✅ 所有检查通过，无问题需确认')
        lines.append('')

    # 在报告末尾添加操作指南
    lines.append('---')
    lines.append('')
    lines.append('## 人工确认指南')
    lines.append('')
    lines.append('1. 逐行检查上表中的问题')
    lines.append('2. 对确认无误的条目，在"确认"列填写 `1`')
    lines.append('3. 保存报告后，运行以下命令保存确认状态：')
    lines.append(f"   ```bash\n   python -m script_v01 approve {output_path}\n   ```")
    lines.append('4. 重新运行 unified 检查，已确认的条目将不再显示：')
    lines.append('   ```bash\n   python -m script_v01 unified <src_dir> <cleaned_dir> <report_dir>\n   ```')
    lines.append('5. 确认所有问题后，运行 chunking：')
    lines.append('   ```bash\n   python -m script_v01 chunk <cleaned_dir> <output_dir>\n   ```')
    lines.append('')

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
        f.write('\n')

    print(f"📋 统一报告已生成：{output_path}")
    print("⏸️  请在报告中标记已确认的问题，然后运行 approve 命令保存")
    print("   全部确认无误后，再运行 chunk 命令进行分片")


def batch_unified(
    src_dir: str,
    cleaned_dir: str,
    report_dir: str,
    report_name: str = 'unified_report.md',
) -> str:
    """批量生成统一报告。

    同时运行目录比对和连续性检查，合并到一个报告中。
    """
    files = sorted(glob.glob(os.path.join(src_dir, '*.md')))
    print(f"\n🔍 开始统一检查，共 {len(files)} 个文件\n{'=' * 50}")

    approved = load_approved(report_dir)
    check_results = []
    continuity_results = []

    for fpath in files:
        filename = os.path.basename(fpath)
        cleaned_path = os.path.join(cleaned_dir, filename.replace('.md', '_cleaned.md'))

        # 目录比对
        cr = _check_file(fpath, cleaned_path, report_dir, generate_single=False)
        if cr:
            check_results.append(cr)

        # 连续性检查
        if os.path.exists(cleaned_path):
            ctr = _continuity_check_file(cleaned_path)
            continuity_results.append(ctr)

        # 打印进度
        c_issues = cr['issue_count'] if cr else 0
        ct_issues = len(ctr['issues']) if 'ctr' in dir() else len(continuity_results[-1]['issues']) if continuity_results else 0
        if cr and cr['has_issues'] or (continuity_results and continuity_results[-1]['issues']):
            print(f"  ⚠️ {filename}：目录 {c_issues} + 连续 {ct_issues}")
        else:
            print(f"  ✅ {filename}")

    print(f"\n{'=' * 50}")

    output_path = os.path.join(report_dir, report_name)
    os.makedirs(report_dir, exist_ok=True)
    _generate_unified_report(check_results, continuity_results, approved, output_path)
    return output_path
