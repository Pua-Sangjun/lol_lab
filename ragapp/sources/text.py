"""HTML → 읽을 수 있는 텍스트. 문단 · 목록 · 제목 경계는 줄바꿈으로 남긴다."""

import html
import re

_BLOCK = re.compile(r"<\s*(/p|br\s*/?|/li|/h[1-6]|/blockquote|/div|hr\s*/?)\s*>", re.I)


def html_to_text(markup: str) -> str:
    text = _BLOCK.sub("\n", markup)
    text = re.sub(r"<\s*li[^>]*>", "- ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)
