from unicodedata import normalize

from domain.archive import active_entries


def same_scope_text(excerpt):
    return " ".join(normalize("NFKC", excerpt).split())


def retrieve(conn, slots, as_of, cutoff=None):
    eligible = [
        row for row in active_entries(conn, slots.venue_code, as_of, cutoff)
        if row["topic"] == slots.topic and row["audience"] in {slots.audience, "general"}
    ]
    if not eligible:
        return "no_evidence", []
    top_level = max((row["audience"] == slots.audience, row["priority"]) for row in eligible)
    top = [row for row in eligible if (row["audience"] == slots.audience, row["priority"]) == top_level]
    if len({same_scope_text(row["excerpt"]) for row in top}) > 1:
        return "conflict", top
    return "answered", top
