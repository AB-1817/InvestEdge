"""Facts read out of an abridged prospectus.

SEBI prescribes the abridged prospectus: a cover with the offer details, then the same numbered sections in the same
order. That makes it possible to read by rule, without an AI model. PDF tables still lose their layout, so every
figure has to pass a check (shares that add up, rows with the expected number of columns, consecutive years). What
doesn't pass is left out, and the page sends the reader to the document.
"""
import io
import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import pypdf

VERSION = 1            # raise it when the rules change, and stored documents are read again
MAX_PAGES = 60

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
REGISTRARS = ("KFin Technologies", "MUFG Intime India", "Link Intime India", "Bigshare Services", "Cameo Corporate Services",
              "Skyline Financial Services", "Purva Sharegistry", "Maashitla Securities", "Integrated Registry Management Services",
              "Kfin Technologies")
TO_CRORE = {"crore": 1.0, "million": 0.1, "lakh": 0.01}
NUMBER = r"\(?-?\d{1,3}(?:,?\d{2,3})*\.\d{2}\)?(?!\d)"
HEADING = re.compile(r"^[ \t]*(?:(\d{1,2})[ \t]*\.[ \t]+)?(\S.*)$", re.M)
TITLES = {1: r"summary of (?:the )?primary business", 2: r"summary of (?:the )?industry", 3: r"(?:details of )?(?:our )?promoter", 4: r"objects? of the",
          5: r"pre.{0,3}(?:offer|issue)", 6: r"summary of.*financial", 7: r"summary of.*(?:key performance|kpi)", 8: r"risk factors",
          9: r".*weighted average cost", 10: r"board of directors", 11: r"auditor", 12: r"summary (?:table )?of (?:the )?outstanding"}
BARE = {n: re.compile(t + r"[^.“”]*$", re.I) for n, t in (
    (1, r"summary of (?:the )?primary business"), (2, r"summary of (?:the )?industry"), (4, r"objects? of the (?:offer|issue)\W*"),
    (6, r"summary of (?:the )?(?:restated|selected|financial)"), (7, r"summary of (?:the )?key performance"), (8, r"risk factors\W*"),
    (9, r"(?:details of (?:the )?)?weighted average cost of acquisition"), (10, r"(?:our )?board of directors(?: and .*)?\W*"),
    (5, r"pre.{0,3}(?:offer|issue) (?:and|shareholding)"),
    (11, r"auditor\S* qualifications?\W*"), (12, r"summary (?:table )?of (?:the )?outstanding"))}


def read_text(data: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(data))
    if len(reader.pages) > MAX_PAGES:
        raise ValueError("too long to be an abridged prospectus")
    return "\n".join(p.extract_text() or "" for p in reader.pages)


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _clean(text: str) -> str:
    """Drops page numbers and running headers, which land in the middle of sentences."""
    keep = []
    for line in text.replace("\f", "\n").replace("\u00a0", " ").splitlines():
        s = line.strip()
        if re.fullmatch(r"\d{0,3}", s) or re.match(r"IN THE NATURE OF ABRIDGED|FEATURES OF THE (?:DRAFT )?RED HERRING", s) or re.fullmatch(r"[A-Z0-9&().,' -]+ LIMITED ?\d*", s):
            continue
        keep.append(s)
    return "\n".join(keep)


def _headings(text: str) -> List[Tuple[int, int, int]]:
    """(number, start, end) of each section heading, accepted only in the prescribed order and with its prescribed
    title. Some files lose the numbers, so a line that is nothing but a title counts too."""
    found: List[Tuple[int, int, int]] = []
    for m in HEADING.finditer(text):
        last = found[-1][0] if found else 0
        title = m[2].strip()
        if m[1]:
            n = int(m[1])
            if n > last and n in TITLES and re.match(TITLES[n], title, re.I):
                found.append((n, m.start(), m.end()))
        elif len(title) < 110 and (last or BARE[1].match(title)):
            bare = next((k for k in BARE if k > last and BARE[k].match(title)), None)
            if bare:
                found.append((bare, m.start(), m.end()))
    return found


def sections(text: str) -> Dict[int, str]:
    found = _headings(text)
    return {n: text[end:(found[i + 1][1] if i + 1 < len(found) else len(text))].strip() for i, (n, _, end) in enumerate(found)}


def _date_after(label: str, flat: str) -> Optional[date]:
    m = re.search(label + r"(?:\W|\d|_|(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day){0,40}?(" + MONTHS + r")\W{0,3}(\d{1,2})\W{0,4}(20\d\d)", flat, re.I)
    if not m:
        return None
    try:
        return datetime.strptime(f"{m[1].title()} {m[2]} {m[3]}", "%B %d %Y").date()
    except ValueError:
        return None


def dates(cover: str) -> Dict[str, str]:
    flat = _flat(cover)
    word = r"(?:BID|ISSUE|OFFER)[/ A-Z]{0,20}"
    # "Opens and closes on" is the anchor investors' single day.
    start = re.search(word + r"(?:OPENS|OPENED|OPENING)(?! AND)", flat, re.I)
    flat_from = flat[start.start():] if start else ""
    opens = _date_after(word + r"(?:OPENS|OPENED|OPENING)(?: ON| DATE)?", flat_from)
    closes = _date_after(word + r"(?:CLOSES|CLOSED|CLOSING)(?: ON| DATE)?", flat_from)
    # Bidding runs for three to ten working days; anything else is a misread.
    if not opens or not closes or not 0 < (closes - opens).days <= 21:
        return {}
    out = {"opens": opens.isoformat(), "closes": closes.isoformat()}
    anchor = _date_after(r"ANCHOR INVESTOR.{0,30}?(?:DATE|PERIOD|ON)(?: OPENS AND CLOSES ON)?", flat)
    if anchor and 0 <= (opens - anchor).days <= 7:
        out["anchor"] = anchor.isoformat()
    return out


CELL = re.compile(r"([\d,]{5,}|\[ ?[●•] ?\]) ?(?:equity|specified).{0,130}?aggrega.{0,18}?(?:₹|Rs\.?|`) ?([\d,]+(?:\.\d+)?|\[ ?[●•] ?\]) ?(million|crore|lakh)", re.I)


def _cell(shares: str, money: str, unit: str) -> Dict[str, float]:
    out: Dict[str, float] = {}
    if shares[0] != "[":
        out["shares"] = int(shares.replace(",", ""))
    if money[0] != "[":
        out["crore"] = round(float(money.replace(",", "")) * TO_CRORE[unit.lower()], 2)
    return out


def size(cover: str) -> Dict[str, Any]:
    """Fresh issue (money for the company), offer for sale (money for existing owners) and the total."""
    flat = _flat(cover)
    m = re.search(r"DETAILS OF (?:THE )?(?:PUBLIC )?(?:OFFER|ISSUE)(?! FOR SALE)(.*?)(?:RISKS? IN RELATION|DETAILS OF (?:THE )?(?:(?:PROMOTER )?SELLING|OFFER FOR SALE))", flat, re.I)
    if not m:
        return {}
    block = m[1]
    kind = re.search(r"fresh issue and (?:an )?offer for sale|fresh issue(?! ?size)|offer for sale(?! ?size)", re.split(r"eligibility", block, maxsplit=1, flags=re.I)[-1], re.I)
    if not kind:
        return {}
    name = kind[0].lower()
    mode = "both" if " and " in name else "fresh" if name.startswith("fresh") else "sale"
    cells = [_cell(*c) for c in CELL.findall(block)]
    out: Dict[str, Any] = {"mode": mode}
    if mode == "both" and len(cells) == 3:
        fresh, sale, total = cells          # the prescribed column order
        for key in ("shares", "crore"):
            if all(key in c for c in cells) and abs(fresh[key] + sale[key] - total[key]) > max(1, total[key] * 0.002):
                return {"mode": mode}       # doesn't add up, so the columns were misread
        for part, cell in zip(("fresh", "sale", "total"), cells, strict=True):
            out.update({f"{part}_{k}": v for k, v in cell.items()})
    elif mode != "both" and len(cells) == 2 and cells[0] == cells[1]:
        out.update({f"total_{k}": v for k, v in cells[0].items()})
    return out


def _value(token: str) -> float:
    n = float(re.sub(r"[(),-]", "", token))
    return -n if token.startswith(("(", "-")) else n


MARK = r"(?:\s*(?:\(\w{1,3}\)|[*^#$@⁽⁾⁰¹²³⁴⁵⁶⁷⁸⁹]))*"
ROWS = (("revenue", r"(?:total )?revenue from operations"), ("profit", r"(?:restated )?(?:net )?profit ?/? ?(?:\(loss\) ?)?(?:after tax|for the (?:period|year)(?: ?/ ?(?:period|year))?)"),
        ("net_worth", r"net ?worth(?:, as restated)?"), ("borrowings", r"total borrowings"))


def financials(section: str) -> Optional[Dict[str, Any]]:
    """The last three full years, in ₹ crore. Part-year columns come first in the prescribed table, so full years are
    the last three numbers in a row, newest first."""
    flat = _flat(section)
    units = {u.lower() for u in re.findall(r"\b(million|crore|lakh)s?\b", flat, re.I)}
    first_row = re.search(NUMBER + r"\s+" + NUMBER, flat)
    if len(units) != 1 or not first_row:
        return None
    years = sorted({int(y) for y in re.findall(r"(?:Fiscals?|FY|March 31,?|March|Years?|and|,|31,)\s*(20\d\d)", flat[:first_row.start()], re.I)}, reverse=True)
    if len(years) != 3 or years[0] - years[2] != 2:
        return None
    scale = TO_CRORE[units.pop()]
    rows: Dict[str, List[float]] = {}
    widths = set()
    for key, pattern in ROWS:
        # After the numbers comes the next label. A digit there means a number was split across lines.
        m = re.search(pattern + MARK + r"((?:\s*" + NUMBER + r"[*^#]?){3,5})(?!\s*(?:\d[\d,]*(?:\.\d|[^\d.,]|$)|\([\d,]+\.\d))", flat, re.I)
        if m:
            rows[key] = [_value(t) for t in re.findall(NUMBER, m[1])]
            widths.add(len(rows[key]))
    if "revenue" not in rows or len(widths) != 1:
        return None
    return {"years": years, "unit": "crore", "rows": {k: [round(v * scale, 2) for v in r[-3:]] for k, r in rows.items()}}


def _paragraphs(text: str) -> List[str]:
    out: List[str] = []
    for line in text.splitlines():
        s = re.sub(r"\s+", " ", line).strip()
        if not s:
            continue
        starts = re.match(r"(?:[•●▪➢–-]|\(?[a-z0-9ivx]{1,3}[.)])\s", s)
        if out and not starts and not re.search(r"[.:;]$", out[-1]):
            out[-1] += " " + s
        else:
            out.append(s)
    return out


def business(section: str) -> Optional[str]:
    """The opening of "Business overview", up to the next lettered heading."""
    m = re.search(r"^\W*(?:a\s*[.)]|\(a\))?\s*business overview[^\n]*\n(.*?)(?=^\W*(?:b\s*[.)]|\(b\)|c\s*[.)])\s|^\W*industr(?:y|ies) served)", section, re.I | re.M | re.S)
    if not m:
        return None
    text = ""
    for p in _paragraphs(m[1]):
        if text and len(text) + len(p) > 900:
            break
        text = f"{text} {p}".strip()
    if len(text) > 1100:
        text = text[:1100].rsplit(". ", 1)[0] + "."
    return text if len(text) > 80 else None


def risks(section: str) -> List[str]:
    """The company's own top risk factors, numbered from 1 without a gap."""
    out: List[str] = []
    for line in section.splitlines():
        s = re.sub(r"\s+", " ", line).strip()
        m = re.match(r"(\d{1,2})[.)]?\s+(.+)", s)
        if m and int(m[1]) == len(out) + 1 and len(out) < 10 and re.match(r"[A-Z“\"\d]", m[2]):
            # A category column, when there is one, runs into the sentence ("Financial We have...").
            out.append(re.sub(r"^(?:Financial|Regulatory|Legal|Operational|Business|Industry|Business/ ?Operational) (?=(?:We|Our|Any|The|If|There|An?)\b)", "", m[2]))
        elif out and s and not re.match(r"For (?:further|more|additional)? ?(?:details|information)", s):
            out[-1] += " " + s
    # A table layout runs headings into the text; then the list isn't quotable.
    if len(out) < 3 or any(re.search(r"Risk Category|S\. ?No|Description of the Risk", r) for r in out):
        return []
    # Whatever went wrong with the layout, a list of names or figures must never be shown as a company's risks.
    sounds = sum(bool(re.search(r"\b(?:risks?|advers\w+|depend\w*|could|may|loss\w*|fail\w*|unable|inability|subject to|not)\b", r, re.I)) for r in out)
    if sounds < len(out) * 0.7 or min(len(r) for r in out) < 25:
        return []
    cut = [r if len(r) <= 420 else r[:420].rsplit(" ", 1)[0] + "…" for r in out]
    return cut


def objects(section: str) -> List[Dict[str, Any]]:
    """What the company's share of the money is for: the table where each row ends in one amount, or else the numbered
    list, without amounts."""
    out = _objects_table(section)
    if out:
        return out
    listed = re.search(r"following objects?[^:]{0,40}:\s*\n(.*)", section, re.I | re.S)
    for p in _paragraphs(listed[1]) if listed else []:
        m = re.match(r"(?:\(?(\d)[.)]|[•●▪])\s*(.{8,220}?)(?:[;.]| and)*\.?$", p)
        if not m or (m[1] and int(m[1]) != len(out) + 1):
            break
        out.append({"name": re.sub(r"[;.]?(?: and)?$", "", m[2]), "crore": None})
    return out if len(out) > 1 else []


def _objects_table(section: str) -> List[Dict[str, Any]]:
    units = {u.lower() for u in re.findall(r"(?:₹|Rs\.?) ?(?:in )?(million|crore|lakh)s?", section, re.I) if u}
    if len(units) != 1:
        return []
    scale = TO_CRORE[units.pop()]
    amount = r"\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|\[ ?[●•] ?\]"
    out: List[Dict[str, Any]] = []
    label = ""
    started = False
    for line in section.splitlines():
        s = re.sub(r"\s+", " ", line).strip()
        if re.match(r"(?:S[r.]?\.? ?No\.? ?)?(?:Particulars|Objects?)\b", s, re.I):
            started, label = True, ""
            continue
        if not started or re.match(r"\(?(?:in )?₹", s):
            continue
        if len(re.findall(NUMBER, s)) > 1:
            return []                       # several amounts a row: which one is which can't be told
        m = re.match(r"(.*?)\s*(?:[*^#]|\(\d\))*\s(" + amount + r")[*^#]*$", " " + s)
        if not m:
            label = f"{label} {s}".strip()
            if len(label) > 400:
                break
            continue
        name = re.sub(r"^(?:(?:estimated )?amount\S*\s*)?(?:(?:\(?\d{1,2}|\(?[ivxa-z]{1,3})[.)]\s|[•●▪]\s*)?", "", f"{label} {m[1]}".strip(), flags=re.I).strip()
        label = ""
        if re.match(r"(?:total|net proceeds|gross proceeds)", name, re.I):
            break
        if len(name) > 8:
            out.append({"name": re.sub(r"\s+", " ", name)[:220], "crore": None if m[2].startswith("[") else round(float(m[2].replace(",", "")) * scale, 2)})
    return out if 0 < len(out) <= 12 and any(o["crore"] for o in out) else []


def parse(text: str) -> Dict[str, Any]:
    text = _clean(text)
    s = sections(text)
    found = _headings(text)
    cover = text[:found[0][1]] if found else text[:9000]
    flat = _flat(cover)
    listed = re.search(r"proposed to be listed on.{0,260}", flat, re.I)
    face = re.search(r"face value (?:of )?(?:₹|Rs\.?|`) ?(\d{1,4}(?:\.\d+)?)", flat, re.I)
    registrar = [r for r in REGISTRARS if r.lower() in flat.lower()]
    auditor = _paragraphs(s.get(11, ""))
    # The section can run into the next heading when that one is missing, so only its first part is quoted.
    said = " ".join(auditor)
    if len(said) > 1200:
        said = said[:1200].rsplit(". ", 1)[0] + "."
    return {
        "dates": dates(cover),
        "size": size(cover),
        "face_value": float(face[1]) if face else None,
        "exchanges": [x for x, w in (("NSE", r"\bNSE\b|National Stock Exchange"), ("BSE", r"\bBSE\b")) if listed and re.search(w, listed[0])],
        "registrar": registrar[0] if registrar else None,
        "business": business(s.get(1, "")),
        "objects": objects(s.get(4, "")),
        "financials": financials(s.get(6, "")),
        "risks": risks(s.get(8, "")),
        "auditor": said if len(said) > 40 and re.search(r"audit", said, re.I) else None,
        "sections": sorted(s),
    }
