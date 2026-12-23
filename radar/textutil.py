"""HTML to text, and sentence splitting. Job text is untrusted: we never execute
or interpret it, we only read it with regexes and escape it on the page."""
from __future__ import annotations

import html
import re

_SCRIPT = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.I | re.S)
_BREAK = re.compile(r"</(p|div|li|ul|ol|tr|h[1-6]|br)\s*>|<br\s*/?>", re.I)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t\x0b\f\r]+")
_NL = re.compile(r"\n{3,}")


def html_to_text(raw: str) -> str:
    """Strip markup to readable text.

    Some ATS APIs (Greenhouse notably) return entity-encoded markup, so the
    document must be unescaped *before* tags are stripped -- otherwise literal
    <div> tags survive into the text the eligibility rules read.
    """
    if not raw:
        return ""
    text = raw
    for _ in range(2):
        unescaped = html.unescape(text)
        if unescaped == text:
            break
        text = unescaped
    text = _SCRIPT.sub(" ", text)
    text = _BREAK.sub("\n", text)
    text = _TAG.sub(" ", text)
    text = html.unescape(text)
    text = text.replace(" ", " ").replace("–", "-").replace("—", "-")
    text = text.replace("’", "'").replace("‘", "'")
    text = _WS.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return _NL.sub("\n\n", text).strip()


_SENT = re.compile(r"(?<=[.!?;:])\s+|\n+")


def sentences(text: str) -> list[str]:
    """Split into clause-sized chunks. Bullet lists in job posts rarely end in
    punctuation, so newlines count as boundaries too."""
    out = []
    for chunk in _SENT.split(text or ""):
        chunk = chunk.strip(" \t-*•")
        if chunk:
            out.append(chunk)
    return out


def shorten_around(text: str, span: "tuple[int, int] | None", limit: int = 240) -> str:
    """Trim a long sentence to a window centred on the clause that mattered.

    Trimming from the start can cut off the decisive phrase -- a posting whose
    requirement is "...and graduating between September 2027 and July 2028" would
    otherwise show evidence that looks unrelated to the label.
    """
    text = _WS.sub(" ", (text or "").replace("\n", " ")).strip()
    if span is None or len(text) <= limit:
        return shorten(text, limit)
    mid = (span[0] + span[1]) // 2
    hi = min(len(text), max(mid + limit // 2, limit))
    lo = max(0, hi - limit)
    frag = text[lo:hi].strip()
    return ("\u2026" if lo > 0 else "") + frag + ("\u2026" if hi < len(text) else "")


def shorten(text: str, limit: int = 220) -> str:
    text = _WS.sub(" ", (text or "").replace("\n", " ")).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0] + "…"
