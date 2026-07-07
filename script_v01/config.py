# -*- coding: utf-8 -*-
"""配置常量与正则表达式。"""
import re

# ── 目录匹配 ──
TOC_TITLE_RE = re.compile(r'^#{1,6}\s+(?:目录|目\s*录|Contents|CONTENTS)')
PLAIN_TOC_RE = re.compile(r'^(.+?)(?:\.{2,}|…{2,})\s*(\d+)$')

# ── 标题编号前缀 ──
HEADING_NUMBER_PREFIX_RE = re.compile(
    r'^(第[一二三四五六七八九十\d]+章|\d+(?:\.\d+)+|\d+\.)'
)
CHAPTER_TITLE_RE = re.compile(
    r'^第[一二三四五六七八九十]+章|^第\d+章|^\d{1,3}\s+(?![\d.．。)）])'
)
NUMBERED_SECTION_RE = re.compile(r'^(\d+(?:\.\d+)+)')
SINGLE_NUMBER_RE = re.compile(r'^(\d+)\s*[.．、](?!\d)')

# ── 序列格式 ──
FULLWIDTH_SEQ_RE = re.compile(r'^（(\d+)）')
HALFWIDTH_SEQ_RE = re.compile(r'^\((\d+)\)')
PAREN_SEQ_RE = re.compile(r'^(\d+)\s*[)）]')
DOT_SEQ_RE = re.compile(r'^(\d+)\s*[.．](?!\d)')

# ── 伪标题 ──
PSEUDO_HEADING_RE = re.compile(r'^#{1,6}\s*(?:\d+|[^\u4e00-\u9fff]{1,10})$')

# ── 其他 ──
MAX_CONSECUTIVE_BLANKS = 2
MIN_SUBSTRING_MATCH_LEN = 6

# ── Chunking 参数 ──
CHUNK_TOKEN_THRESHOLD = 1024
MAGAZINE_L1_THRESHOLD = 20
MAGAZINE_L2_RATIO = 5

# ── 中文数字映射 ──
CHINESE_NUMBERS = {
    '一': 1, '二': 2, '三': 3, '四': 4, '五': 5,
    '六': 6, '七': 7, '八': 8, '九': 9, '十': 10,
    '十一': 11, '十二': 12, '十三': 13, '十四': 14, '十五': 15,
    '十六': 16, '十七': 17, '十八': 18, '十九': 19, '二十': 20,
    '二十一': 21, '二十二': 22, '二十三': 23, '二十四': 24, '二十五': 25,
}
