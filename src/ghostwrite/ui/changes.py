"""Word-level review markup for the read-only Changes pane."""

import re
from difflib import SequenceMatcher
from html import escape


def changes_html(before, after, dark):
    def tokens(text):
        return re.findall(r"\w+|[^\w\s]|\s+", text)

    left, right = tokens(before), tokens(after)
    red = "color:#ffc1c6;background-color:#582633" if dark else "color:#922536;background-color:#ffe1e6"
    green = "color:#a1f5cd;background-color:#144839" if dark else "color:#085d3d;background-color:#d4f7e6"
    parts = ['<div style="white-space:pre-wrap">']
    for op, i, j, k, end in SequenceMatcher(None, left, right).get_opcodes():
        old = escape("".join(left[i:j]))
        new = escape("".join(right[k:end]))
        if op == "equal":
            parts.append(old)
        else:
            if old:
                parts.append(f'<span style="{red};text-decoration:line-through">{old}</span>')
            if old and new:
                parts.append(" ")
            if new:
                parts.append(f'<span style="{green};text-decoration:underline">{new}</span>')
    return "".join(parts) + "</div>"
