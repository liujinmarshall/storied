"""Step 3: rule-based pre-filter and category hints from Wikidata types.

Doc: entries without a lead, with a too-short lead, or whose type is school,
mall, station or administrative area are down-weighted or dropped. Anything
with a heritage designation (P1435) or an NRHP number is never dropped.
"""
from __future__ import annotations

import math

# Dropped outright (unless heritage-designated).
DROP_TYPES = {
    "Q11315", "Q31374404",            # shopping mall / center
    "Q55488", "Q928830", "Q2175765", "Q953806", "Q55678",  # stations & stops
    "Q515", "Q1549591", "Q486972", "Q532", "Q3957", "Q1093829", "Q62049",  # settlements
    "Q123705", "Q47168", "Q15284", "Q1907114", "Q1637706", "Q13220204",   # districts, counties
    "Q79007", "Q34442", "Q83620",     # street, road, thoroughfare
    "Q13226383", "Q1497364",          # generic facility / building complex
    "Q7930989", "Q1076486", "Q483110",  # city park facilities, sports venue, stadium
    "Q1777138", "Q4830453",           # race track, business
}
# Down-weighted.
WEAK_TYPES = {
    "Q3914", "Q9842", "Q159334", "Q9826", "Q2418495", "Q1244442",  # schools
    "Q27686", "Q187456", "Q11707",    # hotel, bar, restaurant
    "Q41176", "Q811979",              # generic building / architectural structure
}
CATEGORY_HINTS = {
    "military": {"Q178561", "Q57821", "Q1785071", "Q245016", "Q18691599", "Q575759", "Q91122",
                 "Q1081138", "Q2215252", "Q20746389", "Q1265953", "Q11446"},
    "aviation": {"Q1248784", "Q695850", "Q62447", "Q44782", "Q728937", "Q12323", "Q1440300",
                 "Q2265915", "Q11446", "Q15079663"},
    "geology": {"Q8502", "Q23397", "Q4022", "Q47089", "Q22698", "Q40080", "Q39816", "Q35666",
                "Q46831", "Q33837", "Q1322134", "Q7944", "Q185113", "Q190429"},
    "architecture": {"Q16970", "Q23413", "Q1802963", "Q3947", "Q839954", "Q4989906", "Q5003624",
                     "Q11303", "Q12280", "Q33506", "Q44539", "Q16560", "Q24398318", "Q2977",
                     "Q160742", "Q1370598", "Q44613", "Q15661340", "Q1081138"},
    "event": {"Q1190554", "Q3839081", "Q168983", "Q7944", "Q178561", "Q2223653"},
    "person": {"Q5", "Q1497375", "Q15623926"},
}


def hint_categories(types: list[str]) -> list[str]:
    return [c for c, s in CATEGORY_HINTS.items() if s.intersection(types)]


def keep(item: dict) -> tuple[bool, str]:
    designated = bool(item.get("heritage") or item.get("nrhp"))
    if DROP_TYPES.intersection(item.get("types", [])) and not designated:
        return False, "dropped type"
    text = item.get("extract_zh") or item.get("extract_en") or item.get("extract_ja") or ""
    if len(text) < 40 and not designated:
        return False, "lead too short"
    return True, ""


def prior_score(item: dict) -> float:
    """Heuristic interest score (1-10) used when no AI score exists, and to
    decide what goes to the model first."""
    views = (item.get("views_en") or 0) + (item.get("views_zh") or 0) + (item.get("views_ja") or 0) / 5
    s = 1.5 + 1.4 * math.log10(views + 1)
    if item.get("heritage") or item.get("nrhp"):
        s += 1.5
    if len(item.get("extract_en") or "") + len(item.get("extract_zh") or "") > 600:
        s += 0.5
    if WEAK_TYPES.intersection(item.get("types", [])):
        s -= 2
    return max(1.0, min(10.0, round(s, 1)))
