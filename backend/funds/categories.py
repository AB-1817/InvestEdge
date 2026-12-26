"""SEBI scheme categories as AMFI prints them.

SEBI renamed the categories in 2026 and each fund house moves over in its own time, so AMFI's file carries both
spellings at once. Ranking on the raw text would split one category into two, so both map to one name here.
"""
import re
from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class Category:
    group: str
    name: str
    rankable: bool   # True when the funds in it follow the same mandate, so comparing returns is fair


_E, _D, _H, _O = "Equity", "Debt", "Hybrid", "Index, ETF and other"
# AMFI's text after the dash, lower case and without a trailing "fund(s)" -> our group and name.
_LIKE_FOR_LIKE: Dict[str, Tuple[str, str]] = {
    "large cap": (_E, "Large cap"), "large & mid cap": (_E, "Large and mid cap"), "mid cap": (_E, "Mid cap"),
    "small cap": (_E, "Small cap"), "multi cap": (_E, "Multi cap"), "flexi cap": (_E, "Flexi cap"),
    "focused": (_E, "Focused"), "value": (_E, "Value"), "contra": (_E, "Contra"),
    "dividend yield": (_E, "Dividend yield"), "elss": (_E, "ELSS tax saver"), "elss- tax saver": (_E, "ELSS tax saver"),
    "overnight": (_D, "Overnight"), "liquid": (_D, "Liquid"), "money market": (_D, "Money market"),
    "ultra short duration": (_D, "Ultra short duration"), "ultra short term": (_D, "Ultra short duration"),
    "low duration": (_D, "Low duration"), "ultra short to short term": (_D, "Low duration"),
    "short duration": (_D, "Short duration"), "short term": (_D, "Short duration"),
    "medium duration": (_D, "Medium duration"), "medium term": (_D, "Medium duration"),
    "medium to long duration": (_D, "Medium to long duration"), "medium to long term": (_D, "Medium to long duration"),
    "long duration": (_D, "Long duration"), "long term": (_D, "Long duration"),
    "dynamic bond": (_D, "Dynamic bond"), "dynamic term": (_D, "Dynamic bond"),
    "corporate bond": (_D, "Corporate bond"), "credit risk": (_D, "Credit risk"),
    "banking and psu": (_D, "Banking and PSU debt"), "banking and psu debt": (_D, "Banking and PSU debt"),
    "gilt": (_D, "Gilt"), "gilt fund with 10 year constant duration": (_D, "10-year constant maturity gilt"),
    "10-year constant maturity gilt": (_D, "10-year constant maturity gilt"),
    "floater": (_D, "Floating rate"), "floating interest rates": (_D, "Floating rate"),
    "aggressive hybrid": (_H, "Aggressive hybrid"), "balanced hybrid": (_H, "Balanced hybrid"),
    "conservative hybrid": (_H, "Conservative hybrid"), "arbitrage": (_H, "Arbitrage"),
    "equity savings": (_H, "Equity savings"), "multi asset allocation": (_H, "Multi asset allocation"),
    "dynamic asset allocation or balanced advantage": (_H, "Balanced advantage"),
    "balanced advantage fund/ dynamic asset allocation": (_H, "Balanced advantage"),
}
# Funds here follow different indices, sectors or goals from one another. Shown, never ranked.
_MIXED: Dict[str, Tuple[str, str]] = {
    "sectoral/ thematic": (_E, "Sectoral and thematic"), "sectoral": (_E, "Sectoral and thematic"),
    "thematic": (_E, "Sectoral and thematic"),
    "index": (_O, "Index funds"), "equity": (_O, "Index funds"), "debt": (_O, "Index funds"), "hybrid": (_O, "Index funds"),
    "other etfs": (_O, "ETFs"), "gold etf": (_O, "ETFs"), "silver etf": (_O, "ETFs"), "equity etf": (_O, "ETFs"),
    "debt etf": (_O, "ETFs"), "other etf": (_O, "ETFs"), "hybrid etf": (_O, "ETFs"), "etfs investing overseas": (_O, "ETFs"),
    "fof domestic": (_O, "Funds of funds, India"), "fund of funds scheme (domestic)": (_O, "Funds of funds, India"),
    "fof overseas": (_O, "Funds of funds, overseas"), "fund of funds investing overseas": (_O, "Funds of funds, overseas"),
    "retirement": (_O, "Retirement"), "children's": (_O, "Children's"), "childrens'": (_O, "Children's"),
}


def classify(header: str) -> Category:
    """`header` is AMFI's section line, e.g. "Open Ended Schemes(Equity Scheme - Flexi Cap Fund)"."""
    text = re.sub(r"\s+", " ", header.replace("\u2019", "'").replace("\ufffd", "'")).strip()
    kind, _, inner = text.partition("(")
    inner = inner.rsplit(")", 1)[0].strip()
    prefix, dash, suffix = inner.partition(" - ")
    label = (suffix if dash else inner).strip()
    key = re.sub(r" funds?$", "", label.lower())
    if "open ended" not in kind.lower():
        return Category(_O, "Closed-ended and interval", False)
    if key in _LIKE_FOR_LIKE and not prefix.lower().startswith("index"):
        group, name = _LIKE_FOR_LIKE[key]
        return Category(group, name, True)
    if prefix.lower().startswith("life cycle"):
        return Category(_O, "Life cycle", False)
    if key in _MIXED:
        group, name = _MIXED[key]
        return Category(group, name, False)
    return Category(_O, label or "Uncategorised", False)   # a category we have not seen: shown as printed, not ranked
