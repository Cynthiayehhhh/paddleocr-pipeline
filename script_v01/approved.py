# -*- coding: utf-8 -*-
"""已确认条目的持久化管理。

approved.json 结构：
{
  "文件名.md": {
    "missing": ["toc_clean", ...],
    "extra": ["full_text", ...],
    "fuzzy": ["toc_clean", ...]
  }
}
"""
import json
import os
import re

APPROVED_FILE = 'approved.json'


def load_approved(report_dir: str) -> dict:
    """加载已确认的条目。"""
    path = os.path.join(report_dir, APPROVED_FILE)
    if not os.path.exists(path):
        return {}
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_approved(report_dir: str, data: dict) -> None:
    """保存已确认的条目。"""
    path = os.path.join(report_dir, APPROVED_FILE)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def is_approved(approved: dict, filename: str, issue_type: str, key: str) -> bool:
    """检查条目是否已确认。"""
    if not key:
        return False
    return key in approved.get(filename, {}).get(issue_type, [])


def approve_item(report_dir: str, filename: str, issue_type: str, key: str) -> None:
    """确认一个条目。"""
    approved = load_approved(report_dir)
    if filename not in approved:
        approved[filename] = {}
    if issue_type not in approved[filename]:
        approved[filename][issue_type] = []
    if key not in approved[filename][issue_type]:
        approved[filename][issue_type].append(key)
    save_approved(report_dir, approved)


def unapprove_item(report_dir: str, filename: str, issue_type: str, key: str) -> None:
    """取消确认一个条目。"""
    approved = load_approved(report_dir)
    items = approved.get(filename, {}).get(issue_type, [])
    if key in items:
        items.remove(key)
    save_approved(report_dir, approved)


def parse_approved_from_report(report_path: str) -> dict:
    """从报告文件中扫描 1 标记，提取已确认的条目。

    支持两种报告格式：
    1. 传统 check 报告：| 错误原因 | 目录标题 | 正文标题 | 确认 |
    2. 统一报告：按文件分组，| 问题类型 | 目标内容 | 实际内容 | 位置 | 确认 |
    """
    approved = {}
    current_file = None

    with open(report_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    for line in lines:
        line = line.strip()

        # 匹配传统格式文件标题: # 1. 书名.md
        m = re.match(r'^# \d+\.\s+(.+)$', line)
        if m:
            current_file = m.group(1) + '.md'
            if current_file not in approved:
                approved[current_file] = {'missing': [], 'extra': [], 'fuzzy': [], 'continuity': []}
            continue

        # 匹配统一格式文件标题: ## 书名
        m = re.match(r'^##\s+(.+)$', line)
        if m:
            current_file = m.group(1) + '.md'
            if current_file not in approved:
                approved[current_file] = {'missing': [], 'extra': [], 'fuzzy': [], 'continuity': []}
            continue

        if not current_file:
            continue

        # 跳过非表格行和表头分隔行
        if not line.startswith('|'):
            continue
        if re.match(r'^\|[-\s|]+\|$', line):
            continue

        cols = [c.strip() for c in line.split('|')]
        if len(cols) < 6:
            continue

        # 确认列是倒数第二列
        confirm_col = cols[-2] if len(cols) >= 6 else ''
        if '1' not in confirm_col:
            continue

        reason = cols[1]
        toc_col = cols[2]
        body_col = cols[3]

        if '疑似缺失' in reason:
            m = re.search(r'（([^）]+)）$', toc_col)
            key = m.group(1) if m else toc_col
            if key and key != '—':
                approved[current_file].setdefault('missing', [])
                approved[current_file]['missing'].append(key)
        elif '疑似多余' in reason:
            body = body_col.replace('`', '').strip()
            if body and body != '—':
                approved[current_file].setdefault('extra', [])
                approved[current_file]['extra'].append(body)
        elif '需人工比对' in reason:
            if toc_col and toc_col != '—':
                approved[current_file].setdefault('fuzzy', [])
                approved[current_file]['fuzzy'].append(toc_col)
        elif '不连续' in reason:
            # continuity：key = 类型_位置（行号+标题）
            pos_col = cols[4] if len(cols) > 4 else ''
            key = f"{reason}_{pos_col}"
            approved[current_file].setdefault('continuity', [])
            approved[current_file]['continuity'].append(key)

    return approved


def merge_approved(report_dir: str, new_approved: dict) -> None:
    """将新扫描到的已确认条目合并到现有的 approved.json 中。"""
    existing = load_approved(report_dir)
    for fname, items in new_approved.items():
        if fname not in existing:
            existing[fname] = items
        else:
            for issue_type, keys in items.items():
                existing[fname].setdefault(issue_type, [])
                for key in keys:
                    if key not in existing[fname][issue_type]:
                        existing[fname][issue_type].append(key)
    save_approved(report_dir, existing)
    total = sum(len(v.get(t, [])) for v in existing.values() for t in ('missing', 'extra', 'fuzzy', 'continuity'))
    print(f"📋 已确认条目已更新，共 {total} 条")
