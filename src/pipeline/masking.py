"""Anonymisation for the look-ahead-bias ablation.

Removes direct identifiers (company name, ticker, CIK/SEC file numbers, executives' names, headquarters address,
web domains) and the flagship product/platform names that would identify the company immediately. Evidence ids are
replaced by opaque aliases in `stages.py` (the EDGAR accession number contains the CIK).

What it cannot remove: reported figures (e.g. a $41B data-center segment) and the general business description
still point to a handful of companies. The ablation is therefore a *partial* test of memorisation, stated as such.
"""
import re

_PRODUCTS = [
    "Blackwell", "Hopper", "Rubin", "Vera", "Grace", "Ampere", "Ada Lovelace", "GeForce", "RTX", "CUDA", "DGX", "HGX",
    "NVLink", "NVL\\d+", "Spectrum-X", "Spectrum", "Quantum-X", "BlueField", "ConnectX", "Omniverse", "Jetson", "Cosmos",
    "Isaac", "Mellanox", "Dynamo", "NIM", "Drive Thor", "Thor", "Orin",
    r"[GH]B?\d{2,3}[A-Z]?", r"B[23]00A?", r"GB[23]00",
]

_PATTERNS = [
    (re.compile(r"\bN\s?VIDIA(?:\s+CORP\s?ORATION|\s+Corporation|\s+Corp\.?)?", re.I), "Company X"),
    (re.compile(r"\bNVDA\b", re.I), "XXXX"),
    (re.compile(r"\b0*1045810\b"), "[CIK]"),
    (re.compile(r"\b0-23985\b|\b94-3177549\b"), "[ID]"),
    (re.compile(r"\b(?:Jensen|Jen-Hsun)\s+Huang\b|\bHuang\b", re.I), "the CEO"),
    (re.compile(r"\b(?:Colette\s+)?Kress\b", re.I), "the CFO"),
    (re.compile(r"2788\s+San\s+Tomas\s+Expressway|Santa\s+Clara(?:,\s*(?:California|CA))?", re.I), "[headquarters]"),
    (re.compile(r"\b(?:" + "|".join(_PRODUCTS) + r")\b"), "[product]"),
]


def mask_text(text: str) -> str:
    for pat, rep in _PATTERNS:
        text = pat.sub(rep, text)
    return text
