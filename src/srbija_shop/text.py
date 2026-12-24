import html
import re
import unicodedata

_PHONE = re.compile(r"(?<![\w.])(?:\+|00)?\d(?:[ \t/.\-()]{0,3}\d){7,13}(?!\w)")


def plain(text: str) -> str:
    """HTML fragment to readable text."""
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", text, flags=re.I)
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def rsd(text: str) -> int | None:
    """'269.568,00 rsd.' -> 269568"""
    match = re.search(r"\d{1,3}(?:\.\d{3})+|\d+", text)
    return int(match[0].replace(".", "")) if match else None


def fold(text: str) -> str:
    """'Čukarica, Đeram' -> 'cukarica, djeram'"""
    text = text.casefold().replace("đ", "dj")
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def slug(text: str) -> str:
    return "-".join(re.findall(r"[a-z0-9]+", fold(text)))


def hide_phones(text: str) -> str:
    def replace(match: re.Match) -> str:
        digits = re.sub(r"\D", "", match[0])
        return "[phone hidden]" if match[0].startswith("+") or digits.startswith(("0", "381")) else match[0]
    return _PHONE.sub(replace, text)
