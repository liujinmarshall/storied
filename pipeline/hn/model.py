"""Shared vocabulary: eras and categories, matching the iOS app."""

# 年代：古代、明清、近代（1840–1949）、现代
ERAS = ["ancient", "mingqing", "modern", "contemporary"]
ERA_ZH = {"ancient": "古代", "mingqing": "明清", "modern": "近代", "contemporary": "现代"}

# 类别：事件、人物、建筑与遗址、战争与军事、航空与交通、地质与自然
CATEGORIES = ["event", "person", "architecture", "military", "aviation", "geology"]
CATEGORY_ZH = {
    "event": "事件",
    "person": "人物",
    "architecture": "建筑与遗址",
    "military": "战争与军事",
    "aviation": "航空与交通",
    "geology": "地质与自然",
}

# What the coordinate points at. "city" means the coordinate is just the
# containing city; those never enter the nearby list.
COORD_KINDS = ["event_site", "building", "monument", "birthplace", "natural", "city"]


def era_for_year(year: int | None) -> str | None:
    if year is None:
        return None
    if year < 1368:
        return "ancient"
    if year < 1840:
        return "mingqing"
    if year < 1950:
        return "modern"
    return "contemporary"
