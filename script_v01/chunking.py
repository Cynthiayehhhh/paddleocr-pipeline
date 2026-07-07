# -*- coding: utf-8 -*-
"""智能分片模块。

策略：
- 杂志/期刊：按一级标题（每篇论文）分片
- 理论书籍：按章计算 token，<1024 按章分片，>=1024 按节分片
"""
import os
import re
import glob
import json

from .config import CHUNK_TOKEN_THRESHOLD, MAGAZINE_L1_THRESHOLD, MAGAZINE_L2_RATIO


def _estimate_tokens(text: str) -> int:
    """估算文本的 token 数。

    中文字符 ≈ 1 token，英文单词 ≈ 1 token。
    简化估算：中文字符数 + 英文单词数。
    """
    chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
    english_words = len(re.findall(r'[a-zA-Z]+', text))
    return chinese_chars + english_words


def _detect_doc_type(headings: list[dict]) -> str:
    """根据标题结构判断文档类型。

    - magazine: 一级标题数量多（>20），每篇论文相对独立
    - textbook: 一级标题数量适中，有层级嵌套的章节结构
    """
    l1_count = sum(1 for h in headings if h['level'] == 1)
    l2_count = sum(1 for h in headings if h['level'] == 2)

    # 一级标题 > MAGAZINE_L1_THRESHOLD 且二级标题/一级标题比例 < MAGAZINE_L2_RATIO → 杂志
    # 杂志论文通常有 2-5 个小节，理论书章节通常有 3-15 个小节
    if l1_count > MAGAZINE_L1_THRESHOLD and l2_count / max(l1_count, 1) < MAGAZINE_L2_RATIO:
        return 'magazine'
    return 'textbook'


def _sanitize_filename(name: str, max_len: int = 80) -> str:
    """清理文件名中的非法字符并截断长度。"""
    # Windows 非法字符
    name = re.sub(r'[\\/:*?"<>|]', '_', name)
    # 去除首尾空格和点号
    name = name.strip(' .')
    # 截断长度
    if len(name) > max_len:
        name = name[:max_len]
    return name


def _parse_headings(lines: list[str]) -> list[dict]:
    """解析文件中的标题结构。"""
    headings = []
    for i, line in enumerate(lines):
        m = re.match(r'^(#{1,2})\s+(.*)$', line.strip())
        if m:
            headings.append({
                'level': len(m.group(1)),
                'text': m.group(2).strip(),
                'line_idx': i,
            })
    return headings


def _get_section_ranges(headings: list[dict], total_lines: int) -> list[dict]:
    """根据一级标题，计算每个章节的行范围。"""
    l1_headings = [h for h in headings if h['level'] == 1]
    ranges = []
    for i, h in enumerate(l1_headings):
        start = h['line_idx']
        end = l1_headings[i + 1]['line_idx'] if i + 1 < len(l1_headings) else total_lines
        ranges.append({
            'title': h['text'],
            'start': start,
            'end': end,
            'sub_headings': [sh for sh in headings if sh['level'] == 2 and start < sh['line_idx'] < end],
        })
    return ranges


def _chunk_by_l1(lines: list[str], ranges: list[dict]) -> list[dict]:
    """按一级标题分片（杂志模式）。"""
    chunks = []
    for r in ranges:
        content_lines = lines[r['start']:r['end']]
        content = ''.join(content_lines).strip()
        chunks.append({
            'title': r['title'],
            'level': 1,
            'token_count': _estimate_tokens(content),
            'content': content,
        })
    return chunks


def _chunk_smart(lines: list[str], ranges: list[dict]) -> list[dict]:
    """智能分片（理论书籍模式）：按章 token 决定按章或按节分片。"""
    chunks = []
    for r in ranges:
        content_lines = lines[r['start']:r['end']]
        content = ''.join(content_lines).strip()
        token_count = _estimate_tokens(content)

        if token_count < CHUNK_TOKEN_THRESHOLD or not r['sub_headings']:
            # 信息密度小，按章分片
            chunks.append({
                'title': r['title'],
                'level': 1,
                'token_count': token_count,
                'content': content,
            })
        else:
            # 信息密度大，按节分片
            sub = r['sub_headings']
            for j, sh in enumerate(sub):
                s_start = sh['line_idx']
                s_end = sub[j + 1]['line_idx'] if j + 1 < len(sub) else r['end']
                s_lines = lines[s_start:s_end]
                s_content = ''.join(s_lines).strip()
                chunks.append({
                    'title': f"{r['title']} > {sh['text']}",
                    'level': 2,
                    'token_count': _estimate_tokens(s_content),
                    'content': s_content,
                })

    return chunks


def chunk_file(filepath: str, output_dir: str) -> dict:
    """对单个 cleaned 文件进行智能分片。

    返回统计信息字典。
    """
    filename = os.path.basename(filepath)
    book_name = filename.replace('_cleaned.md', '')

    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    headings = _parse_headings(lines)
    doc_type = _detect_doc_type(headings)
    ranges = _get_section_ranges(headings, len(lines))

    if doc_type == 'magazine':
        chunks = _chunk_by_l1(lines, ranges)
    else:
        chunks = _chunk_smart(lines, ranges)

    # 每本书创建独立子文件夹
    book_dir = os.path.join(output_dir, book_name)
    os.makedirs(book_dir, exist_ok=True)

    used_names = set()
    for i, chunk in enumerate(chunks, 1):
        safe_book = _sanitize_filename(book_name, max_len=40)
        safe_title = _sanitize_filename(chunk['title'], max_len=40)
        chunk_filename = f"{safe_book}_{safe_title}.md"
        # 处理文件名冲突
        if chunk_filename in used_names:
            chunk_filename = f"{safe_book}_{safe_title}_{i:03d}.md"
        used_names.add(chunk_filename)
        chunk_path = os.path.join(book_dir, chunk_filename)
        with open(chunk_path, 'w', encoding='utf-8') as f:
            f.write(f"# {chunk['title']}\n\n")
            f.write(chunk['content'])
            f.write('\n')

    # 构建元数据（由 batch_chunk 汇总到根目录 _chunk_summary.json）
    meta = {
        'book_name': book_name,
        'doc_type': doc_type,
        'l1_count': sum(1 for h in headings if h['level'] == 1),
        'l2_count': sum(1 for h in headings if h['level'] == 2),
        'chunk_count': len(chunks),
        'chunks': [
            {
                'index': i + 1,
                'title': c['title'],
                'level': c['level'],
                'token_count': c['token_count'],
            }
            for i, c in enumerate(chunks)
        ],
    }
    return meta


def batch_chunk(cleaned_dir: str, output_dir: str) -> None:
    """批量分片目录下所有 cleaned 文件。"""
    files = sorted(glob.glob(os.path.join(cleaned_dir, '*_cleaned.md')))
    print(f"\n📦 开始智能分片，共 {len(files)} 个文件\n{'=' * 50}")

    all_meta = []
    for fpath in files:
        meta = chunk_file(fpath, output_dir)
        all_meta.append(meta)
        type_label = '杂志' if meta['doc_type'] == 'magazine' else '理论书'
        print(f"  📄 {meta['book_name']} ({type_label})")
        print(f"     一级标题: {meta['l1_count']}  二级标题: {meta['l2_count']}  → 分片: {meta['chunk_count']} 个")

    # 汇总报告
    summary_path = os.path.join(output_dir, '_chunk_summary.json')
    with open(summary_path, 'w', encoding='utf-8') as f:
        json.dump(all_meta, f, ensure_ascii=False, indent=2)

    print(f"\n{'=' * 50}")
    print(f"📦 分片完成，输出目录: {output_dir}")
    print(f"📋 汇总报告: {summary_path}")
