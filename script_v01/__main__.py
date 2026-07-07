# -*- coding: utf-8 -*-
"""CLI 入口。

支持八种模式：
1. 单文件清洗:    python -m script_v01 <输入.md> <输出.md>
2. 批量清洗:      python -m script_v01 batch <src_dir> <out_dir>
3. 目录检查:      python -m script_v01 check <src_dir> <cleaned_dir> <report_dir>
4. 连续性检查:    python -m script_v01 continuity <cleaned_dir> <report_dir>
5. 去除页码:      python -m script_v01 strip-pages <cleaned_dir>
6. 确认条目:      python -m script_v01 approve <report_path>
7. 智能分片:      python -m script_v01 chunk <cleaned_dir> <output_dir>
8. 统一检查:      python -m script_v01 unified <src_dir> <cleaned_dir> <report_dir>
"""
import sys
import os
import glob

from .pipeline import process_file
from .checker import batch_check


def _batch_process(src_dir: str, out_dir: str):
    """批量清洗目录下的所有 .md 文件。"""
    files = sorted(glob.glob(os.path.join(src_dir, '*.md')))
    print(f"批量处理 {len(files)} 个文件 → {out_dir}\n")
    os.makedirs(out_dir, exist_ok=True)
    for fpath in files:
        fname = os.path.basename(fpath)
        outpath = os.path.join(out_dir, fname.replace('.md', '_cleaned.md'))
        try:
            process_file(fpath, outpath)
        except Exception as e:
            print(f"  ❌ {fname}: {e}")
    print("\n批量处理完成")
    print("\n⏸️  下一步：运行 unified 检查生成报告")
    print(f"   python -m script_v01 unified <src_dir> {out_dir} <report_dir>")
    print("   检查报告后人工确认，全部通过后再运行 chunk 分片")


def main():
    if len(sys.argv) < 2:
        print("用法:")
        print("  单文件清洗:    python -m script_v01 <输入.md> <输出.md>")
        print("  批量清洗:      python -m script_v01 batch <src_dir> <out_dir>")
        print("  目录检查:      python -m script_v01 check <src_dir> <cleaned_dir> <report_dir>")
        print("  连续性检查:    python -m script_v01 continuity <cleaned_dir> <report_dir>")
        print("  去除页码:      python -m script_v01 strip-pages <cleaned_dir>")
        print("  确认条目:      python -m script_v01 approve <report_path>")
        print("  智能分片:      python -m script_v01 chunk <cleaned_dir> <output_dir>")
        print("  统一检查:      python -m script_v01 unified <src_dir> <cleaned_dir> <report_dir>")
        print("\n确认条目说明：")
        print("  在报告的'确认'列手动添加 1 标记后，运行 approve 命令扫描报告，")
        print("  已标记的条目将被保存到 approved.json，下次 check 时自动过滤。")
        sys.exit(1)

    mode = sys.argv[1]

    if mode == 'batch':
        if len(sys.argv) < 4:
            print("用法: python -m script_v01 batch <src_dir> <out_dir>")
            sys.exit(1)
        _batch_process(sys.argv[2], sys.argv[3])
    elif mode == 'check':
        if len(sys.argv) < 5:
            print("用法: python -m script_v01 check <src_dir> <cleaned_dir> <report_dir>")
            sys.exit(1)
        batch_check(sys.argv[2], sys.argv[3], sys.argv[4])
    elif mode == 'continuity':
        if len(sys.argv) < 4:
            print("用法: python -m script_v01 continuity <cleaned_dir> <report_dir>")
            sys.exit(1)
        from .continuity import batch_check as continuity_batch_check
        continuity_batch_check(sys.argv[2], sys.argv[3])
    elif mode == 'strip-pages':
        if len(sys.argv) < 3:
            print("用法: python -m script_v01 strip-pages <cleaned_dir>")
            sys.exit(1)
        from .strip_pages import batch_strip
        batch_strip(sys.argv[2])
    elif mode == 'approve':
        if len(sys.argv) < 3:
            print("用法: python -m script_v01 approve <report_path>")
            print("说明：扫描报告中的 1 标记，保存到 approved.json")
            sys.exit(1)
        report_path = sys.argv[2]
        report_dir = os.path.dirname(os.path.abspath(report_path))
        from .approved import parse_approved_from_report, merge_approved
        new_approved = parse_approved_from_report(report_path)
        if new_approved:
            merge_approved(report_dir, new_approved)
        else:
            print("⚠️ 未在报告中找到 1 标记")
    elif mode == 'chunk':
        if len(sys.argv) < 4:
            print("用法: python -m script_v01 chunk <cleaned_dir> <output_dir>")
            print("说明：对 cleaned 文件进行智能分片")
            sys.exit(1)
        from .chunking import batch_chunk
        batch_chunk(sys.argv[2], sys.argv[3])
    elif mode == 'unified':
        if len(sys.argv) < 5:
            print("用法: python -m script_v01 unified <src_dir> <cleaned_dir> <report_dir>")
            print("说明：合并目录比对和连续性检查到一个报告")
            sys.exit(1)
        from .unified import batch_unified
        batch_unified(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        # 单文件模式
        if len(sys.argv) < 3:
            print("用法: python -m script_v01 <输入.md> <输出.md>")
            sys.exit(1)
        process_file(sys.argv[1], sys.argv[2])


if __name__ == '__main__':
    main()
