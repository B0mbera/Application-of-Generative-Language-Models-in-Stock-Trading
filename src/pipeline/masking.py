"""Anonymisation for the look-ahead-bias ablation: remove company name, ticker and CEO name."""
import re

_PATTERNS = [
    (re.compile(r"N\s?VIDIA(?:\s+CORP\s?ORATION|\s+Corporation|\s+Corp\.?)?", re.I), "Company X"),
    (re.compile(r"\bNVDA\b", re.I), "XXXX"),
    (re.compile(r"Jensen\s+Huang|Jen-Hsun\s+Huang", re.I), "the CEO"),
]


def mask_text(text: str) -> str:
    for pat, rep in _PATTERNS:
        text = pat.sub(rep, text)
    return text
