from dataclasses import asdict

from core.errors import DomainError
from domain import context, retrieval, synthesis
from domain.archive import REVISION_FIELDS
from domain.venues import list_venues


def list_sessions(conn):
    return conn.execute("SELECT * FROM desk_conversations ORDER BY id DESC").fetchall()


def create(conn, as_of, agent):
    return conn.execute("""
        INSERT INTO desk_conversations(as_of,agent_name) VALUES (%s,%s) RETURNING *
    """, (as_of, agent)).fetchone()


def require_session(conn, session_id, *, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    row = conn.execute("SELECT * FROM desk_conversations WHERE id=%s" + suffix, (session_id,)).fetchone()
    if row is None:
        raise DomainError(404, "会话不存在")
    return row


def respond(conn, session_id, question):
    session = require_session(conn, session_id, lock=True)
    venues = list_venues(conn)
    slots, clarification = context.resolve(question, session, venues)
    if clarification is None:
        outcome, evidence = retrieval.retrieve(conn, slots, session["as_of"])
        venue_label = next(venue["label"] for venue in venues if venue["code"] == slots.venue_code)
        response_text = synthesis.answer(outcome, venue_label, slots, session["as_of"], evidence)
    else:
        outcome, evidence, response_text = "clarify", [], clarification

    values = {"session_id": session_id, "question": question, "outcome": outcome, "answer": response_text,
              **asdict(slots)}
    turn = conn.execute("""
        INSERT INTO conversation_turns(conversation_id,question,outcome,answer,venue_code,topic,audience)
        VALUES (%(session_id)s,%(question)s,%(outcome)s,%(answer)s,%(venue_code)s,%(topic)s,%(audience)s)
        RETURNING id
    """, values).fetchone()
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO turn_citations(turn_id,revision_id,ordinal) VALUES (%s,%s,%s)",
                          [(turn["id"], row["id"], index) for index, row in enumerate(evidence, 1)])
    conn.execute("""
        UPDATE desk_conversations SET venue_code=%(venue_code)s,topic=%(topic)s,audience=%(audience)s
        WHERE id=%(session_id)s
    """, values)
    return {"session_id": session_id, "turn_id": turn["id"], "outcome": outcome}


def transcript(conn, session_id):
    session = require_session(conn, session_id)
    turns = conn.execute("""
        SELECT * FROM conversation_turns WHERE conversation_id=%s ORDER BY id
    """, (session_id,)).fetchall()
    citations = conn.execute(f"""
        SELECT citation.turn_id, citation.ordinal, {REVISION_FIELDS}
        FROM turn_citations citation JOIN conversation_turns turn ON turn.id=citation.turn_id
        JOIN policy_revisions revision ON revision.id=citation.revision_id
        JOIN policy_documents document ON document.code=revision.document_code
        WHERE turn.conversation_id=%s ORDER BY citation.turn_id,citation.ordinal
    """, (session_id,)).fetchall()
    grouped = {row["id"]: [] for row in turns}
    for citation in citations:
        grouped[citation["turn_id"]].append(citation)
    return {"session": session, "turns": [{**turn, "citations": grouped[turn["id"]]} for turn in turns]}
