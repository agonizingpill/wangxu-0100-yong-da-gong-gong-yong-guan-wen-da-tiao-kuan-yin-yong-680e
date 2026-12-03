from dataclasses import dataclass

from domain.intents import audience_hits, normalized, topic_hits, venue_hits

TOPIC_LABELS = {"entry": "入场凭证", "hours": "开放时段", "ticket": "票价与购票"}
AUDIENCE_LABELS = {"general": "普通访客", "student": "学生", "member": "会员"}


@dataclass
class KnownSlots:
    venue_code: str | None
    topic: str | None
    audience: str | None


def resolve(question, current, venues):
    text = normalized(question)
    venues_found = venue_hits(text, venues)
    topics_found = topic_hits(text)
    audiences_found = audience_hits(text)
    venue = one_or_old(venues_found, current["venue_code"])
    topic = one_or_old(topics_found, current["topic"])
    audience = one_or_old(audiences_found, current["audience"])
    if not audiences_found and topic == "hours":
        audience = "general"
    elif not audiences_found and current["topic"] == "hours" and topic != "hours":
        audience = None
    updated = KnownSlots(venue, topic, audience)
    if not venue:
        allowed = [row["label"] for row in venues if not venues_found or row["code"] in venues_found]
        return updated, "请确认要查询的场馆（" + "、".join(allowed) + "）。"
    if not topic:
        return updated, "请确认你要查询开放时段、票价与购票，还是入场凭证。"
    if not audience:
        return updated, "请确认适用对象是普通访客、学生，还是会员。"
    return updated, None


def one_or_old(matches, previous):
    if not matches:
        return previous
    return matches[0] if len(matches) == 1 else None
