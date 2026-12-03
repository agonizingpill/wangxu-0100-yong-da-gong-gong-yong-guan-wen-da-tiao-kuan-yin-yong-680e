import re
from unicodedata import normalize

TOPIC_SIGNALS = {
    "hours": (("几点", 3), ("开门", 3), ("闭馆", 3), ("营业", 3), ("开放", 2), ("时段", 2)),
    "ticket": (("票价", 3), ("多少钱", 3), ("购票", 3), ("预约票", 2), ("售价", 3), ("票", 1)),
    "entry": (("入场", 3), ("证件", 3), ("核验", 3), ("能进", 2), ("资格", 2)),
}
AUDIENCE_TERMS = {
    "general": ("普通", "成人", "市民", "散客"),
    "student": ("学生", "在校"),
    "member": ("会员", "持年卡", "年卡用户"),
}


def normalized(text):
    return re.sub(r"[^\w\u3400-\u9fff]+", "", normalize("NFKC", text).casefold())


def topic_hits(text):
    matches = {topic: sum(weight for term, weight in terms if term in text)
               for topic, terms in TOPIC_SIGNALS.items()}
    high = max(matches.values())
    return [topic for topic, score in matches.items() if high > 0 and score == high]


def audience_hits(text):
    return [audience for audience, terms in AUDIENCE_TERMS.items() if any(term in text for term in terms)]


def venue_hits(text, venues):
    mentions = []
    for venue in venues:
        for label in [venue["label"], *venue["aliases"]]:
            term = normalized(label)
            for match in re.finditer(re.escape(term), text):
                mentions.append((match.start(), match.end(), venue["code"]))
    return sorted({
        code for start, end, code in mentions
        if not any(other_start <= start and other_end >= end and other_end - other_start > end - start
                   for other_start, other_end, _ in mentions)
    })
