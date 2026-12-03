from domain.context import AUDIENCE_LABELS, TOPIC_LABELS


def answer(outcome, venue_name, slots, as_of, evidence):
    scope = f"按 {as_of.isoformat()} 生效的{venue_name}条款，适用对象为{AUDIENCE_LABELS[slots.audience]}。"
    topic = TOPIC_LABELS[slots.topic]
    if outcome == "no_evidence":
        return f"{scope} 当前没有可引用的{topic}条款，请联系场馆服务台核实。"
    if outcome == "conflict":
        return f"{scope} 同级来源对{topic}有不同说明，请凭引用联系场馆服务台复核。"
    first = evidence[0]
    source = f"{first['title']} {first['edition']} 第{first['section']}条"
    return f"{scope} {first['excerpt']}（{source}）"
