import html
import re


def plain(text: str) -> str:
    """HTML fragment to readable text."""
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", text, flags=re.I)
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def rsd(text: str) -> int | None:
    """'269.568,00 rsd.' -> 269568"""
    match = re.search(r"\d{1,3}(?:\.\d{3})+|\d+", text)
    return int(match[0].replace(".", "")) if match else None
