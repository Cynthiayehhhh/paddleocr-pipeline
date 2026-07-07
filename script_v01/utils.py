# -*- coding: utf-8 -*-
"""通用工具函数。"""
import re
from dataclasses import dataclass

from .config import (
    HEADING_NUMBER_PREFIX_RE, CHAPTER_TITLE_RE, NUMBERED_SECTION_RE,
    FULLWIDTH_SEQ_RE, HALFWIDTH_SEQ_RE, PAREN_SEQ_RE, DOT_SEQ_RE,
)


@dataclass
class HeadingInfo:
    level: int
    text: str


def parse_heading(line: str) -> HeadingInfo | None:
    m = re.match(r'^(#{1,6})\s+(.*)$', line.strip())
    if m:
        return HeadingInfo(len(m.group(1)), m.group(2).strip())
    return None


def is_chapter_title(text: str) -> bool:
    return bool(CHAPTER_TITLE_RE.match(text.strip()))


def extract_clean_title(text: str) -> str:
    text = text.strip()
    # 去掉上角标残留（如 $ ^{*} $、$ ^{①} $），可能在文本中间或尾部
    text = re.sub(r'\s*\$\s*\^\{[^}]*\}\s*\$\s*', ' ', text).strip()
    text = re.sub(r'\s*\$\s*\^?\{?\*?\}?\s*\$\s*', ' ', text).strip()
    # 去掉尾部的 * 标记（如 周俭*）
    text = re.sub(r'\s*\*\s*$', '', text).strip()
    # 去掉作者/页码后缀（如 …… 谢来荣、..... 沈清基、
    # 匹配多种分隔符：中文省略号…、中点号·、半角点号.
    # 支持括号内的机构名/补充信息，如 张尚武（建构乡村规划体系）
    # 注意：字符类使用 [a-zA-Z] 而非 \w，避免数字被误认为作者名/标题内容
    text = re.sub(r'\s*[…·.]+\s*[\u4e00-\u9fff_a-zA-Z（）()]{1,20}(?:\s+[\u4e00-\u9fff_a-zA-Z（）()]{1,20})*$', '', text).strip()
    # 去掉反斜杠分隔的作者名（如 \ 赵民、研究\王建军），允许在文本中间出现
    text = re.sub(r'\s*\\\s*[\u4e00-\u9fff_a-zA-Z]{1,20}(?:\s+[\u4e00-\u9fff_a-zA-Z]{1,20})*', '', text).strip()
    # 剥离中英文混合标题中的英文翻译部分（如"中文标题 Research on..."）
    # 贪婪匹配到最后一个中文字符，确保不将中间作者名误判为标题结尾
    if re.search(r'[\u4e00-\u9fff]', text):
        # 匹配中文后的英文翻译（以空格+大写字母或中文破折号—开头，英文部分>15字符）
        m = re.match(r'^(.*[\u4e00-\u9fff])\s+[A-Z—][a-zA-Z\s\-""\'\'（）():：，,—.]{15,}', text)
        if m:
            text = m.group(1).strip()
    if not text:
        return ''
    # 去掉开头的编号前缀
    # 1. 第X章
    m = re.match(r'^(第[一二三四五六七八九十\d]+章)\s*', text)
    if m:
        return text[m.end():].strip()
    # 2. 多级编号（1.1、1。2、1．2）
    m = re.match(r'^(\d+(?:[.．。]\d+)+)\s*', text)
    if m:
        return text[m.end():].strip()
    # 3. 单数字+点号（1.、1。、1．）
    m = re.match(r'^(\d+[.．。])\s*', text)
    if m:
        return text[m.end():].strip()
    # 4. 单数字+空格（如 "1 绪论"），限制1-3位，避免年份（如"2025 年"）被误当作序号
    m = re.match(r'^(\d{1,3})\s+', text)
    if m:
        return text[m.end():].strip()
    return text.strip()


def _number_prefix(text: str) -> str:
    s = text.strip()
    # 半角点号多级编号
    m = NUMBERED_SECTION_RE.match(s)
    if m:
        return m.group(1)
    # 全角句号多级编号（如 1。2、1．2）
    m = re.match(r'^(\d+(?:[。．]\d+)+)', s)
    if m:
        return m.group(1).replace('。', '.').replace('．', '.')
    # 限制1-3位，避免四位数年份被当作编号前缀
    m = re.match(r'^(\d{1,3})', s)
    return m.group(1) if m else ''


def get_sequence_pattern(text: str):
    """返回文本匹配的序列模式及其编号值。"""
    for pat in (FULLWIDTH_SEQ_RE, HALFWIDTH_SEQ_RE, PAREN_SEQ_RE, DOT_SEQ_RE):
        m = pat.match(text)
        if m:
            return pat, int(m.group(1))
    return None, None


def is_special_section(text: str) -> bool:
    return text.strip() in ('参考文献', '后记', '附录', '索引')
