from dataclasses import dataclass

from core.db import transaction
from core.errors import DomainError
from core.jobs import enqueue
from domain import retrieval, synthesis
from domain.archive import REVISION_FIELDS
from domain.intents import normalized, venue_hits
from domain.venues import list_venues, require_venue

CORRECTION_KIND = "swimdesk:venue-correction"
CORRECTION_FIELDS = (
    "id, conversation_id, target_turn_id, wrong_venue_code, correct_venue_code, agent_name, "
    "status, snapshot_max_turn_id, failure_reason, created_at, completed_at"
)


@dataclass
class ReanswerSlots:
    venue_code: str
    topic: str
    audience: str


def get_correction(conn, correction_id, *, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    row = conn.execute(
        f"SELECT {CORRECTION_FIELDS} FROM venue_corrections WHERE id=%s" + suffix,
        (correction_id,),
    ).fetchone()
    if row is None:
        raise DomainError(404, "更正记录不存在")
    return row


def pending_correction(conn, session_id):
    return conn.execute(
        "SELECT * FROM venue_corrections WHERE conversation_id=%s AND status='pending' LIMIT 1",
        (session_id,),
    ).fetchone()


def effective_venue_for_turn(conn, turn_id):
    """Venue currently shown for a turn: the latest completed reanswer wins, else the original."""
    row = conn.execute("""
        SELECT reanswer.venue_code
        FROM turn_reanswers reanswer
        JOIN venue_corrections correction ON correction.id=reanswer.correction_id
        WHERE reanswer.turn_id=%s AND correction.status='completed'
        ORDER BY correction.id DESC LIMIT 1
    """, (turn_id,)).fetchone()
    return row["venue_code"] if row else None


def list_corrections(conn, session_id=None):
    if session_id is None:
        return conn.execute(
            f"SELECT {CORRECTION_FIELDS} FROM venue_corrections ORDER BY id DESC"
        ).fetchall()
    return conn.execute(
        f"SELECT {CORRECTION_FIELDS} FROM venue_corrections WHERE conversation_id=%s ORDER BY id",
        (session_id,),
    ).fetchall()


def submit(conn, session_id, body, agent_name):
    # Lock the session so two corrections cannot race past the single-open index together.
    session = conn.execute(
        "SELECT * FROM desk_conversations WHERE id=%s FOR UPDATE", (session_id,)
    ).fetchone()
    if session is None:
        raise DomainError(404, "会话不存在")
    target = conn.execute(
        "SELECT * FROM conversation_turns WHERE id=%s AND conversation_id=%s",
        (body.target_turn_id, session_id),
    ).fetchone()
    if target is None:
        raise DomainError(404, "该会话没有这条问答")
    if target["outcome"] == "clarify" or target["venue_code"] is None:
        raise DomainError(409, "澄清问句没有已答复场馆，不能更正")
    correct = require_venue(conn, body.correct_venue_code)
    # Compare against the venue currently in effect for the turn, so a turn already
    # corrected once can be corrected again (including back to its original venue).
    current_venue = effective_venue_for_turn(conn, target["id"]) or target["venue_code"]
    if current_venue == correct["code"]:
        raise DomainError(409, "这条问答当前就是该场馆，无需更正")

    open_correction = pending_correction(conn, session_id)
    if open_correction is not None:
        # Idempotent resubmission of the same correction is not registered twice.
        if open_correction["target_turn_id"] == target["id"] and \
                open_correction["correct_venue_code"] == correct["code"]:
            return open_correction, False
        raise DomainError(409, "本会话已有进行中的更正，请等其完成")

    max_turn = conn.execute(
        "SELECT max(id) AS max_id FROM conversation_turns WHERE conversation_id=%s",
        (session_id,),
    ).fetchone()["max_id"]
    correction = conn.execute("""
        INSERT INTO venue_corrections(
            conversation_id, target_turn_id, wrong_venue_code, correct_venue_code,
            agent_name, snapshot_max_turn_id)
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING *
    """, (session_id, target["id"], current_venue, correct["code"],
          agent_name, max_turn)).fetchone()
    job = enqueue(conn, CORRECTION_KIND, {"correction_id": correction["id"]})
    correction["job_id"] = job["id"]
    return correction, True


def retry(conn, correction_id):
    correction = get_correction(conn, correction_id, lock=True)
    if correction["status"] == "pending":
        return correction, False
    if correction["status"] == "completed":
        raise DomainError(409, "更正已经完成，无需重试")
    conn.execute("""
        UPDATE venue_corrections SET status='pending', failure_reason=NULL, completed_at=NULL
        WHERE id=%s
    """, (correction_id,))
    job = enqueue(conn, CORRECTION_KIND, {"correction_id": correction_id})
    refreshed = get_correction(conn, correction_id)
    refreshed["job_id"] = job["id"]
    return refreshed, True


def turn_declares_venue(question, venues):
    """A turn names its own venue only when exactly one venue matches the original question."""
    return len(venue_hits(normalized(question), venues)) == 1


def _write_reanswer(conn, turn, session, slots, correction, ordinal):
    # Reanswer against clauses published before the original question was asked,
    # while keeping the query date fixed at the session's business date.
    outcome, evidence = retrieval.retrieve(conn, slots, session["as_of"], turn["created_at"])
    venues = list_venues(conn)
    venue_label = next(venue["label"] for venue in venues if venue["code"] == slots.venue_code)
    response_text = synthesis.answer(outcome, venue_label, slots, session["as_of"], evidence)
    reanswer = conn.execute("""
        INSERT INTO turn_reanswers(
            turn_id, correction_id, venue_code, topic, audience, outcome, answer, ordinal)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *
    """, (turn["id"], correction["id"], slots.venue_code, slots.topic, slots.audience,
          outcome, response_text, ordinal)).fetchone()
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO reanswer_citations(reanswer_id,revision_id,ordinal) VALUES (%s,%s,%s)",
            [(reanswer["id"], row["id"], index) for index, row in enumerate(evidence, 1)],
        )
    return reanswer


def run_correction(correction_id):
    """Process one correction on its own connection so each turn commits independently; an
    interrupted run resumes from the first turn that still lacks a stored reanswer."""
    with transaction() as conn:
        correction = get_correction(conn, correction_id, lock=True)
        if correction["status"] != "pending":
            return {"correction_id": correction_id, "status": correction["status"]}
        session = conn.execute(
            "SELECT * FROM desk_conversations WHERE id=%s",
            (correction["conversation_id"],),
        ).fetchone()
        turns = conn.execute("""
            SELECT * FROM conversation_turns
            WHERE conversation_id=%s AND id BETWEEN %s AND %s ORDER BY id
        """, (correction["conversation_id"], correction["target_turn_id"],
              correction["snapshot_max_turn_id"])).fetchall()
        venues = list_venues(conn)

    ordinal = 0
    last_reanswer = None
    reached_snapshot_end = True
    for turn in turns:
        # The correction chain stops at the first later question naming its own venue:
        # that turn and everything after it keep their original answers.
        if turn["id"] != correction["target_turn_id"] and turn_declares_venue(turn["question"], venues):
            reached_snapshot_end = False
            break
        if turn["venue_code"] is None:
            continue
        ordinal += 1
        with transaction() as conn:
            existing = conn.execute(
                "SELECT * FROM turn_reanswers WHERE turn_id=%s AND correction_id=%s",
                (turn["id"], correction_id),
            ).fetchone()
            if existing is not None:
                last_reanswer = existing
                continue
            slots = ReanswerSlots(correction["correct_venue_code"], turn["topic"], turn["audience"])
            last_reanswer = _write_reanswer(conn, turn, session, slots, correction, ordinal)

    with transaction() as conn:
        conn.execute("""
            UPDATE venue_corrections SET status='completed', completed_at=now(), failure_reason=NULL
            WHERE id=%s
        """, (correction_id,))
        # Only adopt the corrected chain for future inheritance when the correction ran
        # through the latest snapshot turn; an early explicit-venue turn already defines
        # the session's current slots and must not be regressed.
        if reached_snapshot_end and last_reanswer is not None:
            conn.execute("""
                UPDATE desk_conversations SET venue_code=%s, topic=%s, audience=%s WHERE id=%s
            """, (last_reanswer["venue_code"], last_reanswer["topic"],
                  last_reanswer["audience"], correction["conversation_id"]))
    return {"correction_id": correction_id, "status": "completed", "turns": ordinal}


def mark_failed(correction_id, reason):
    with transaction() as conn:
        conn.execute("""
            UPDATE venue_corrections SET status='failed', failure_reason=%s, completed_at=now()
            WHERE id=%s AND status='pending'
        """, (reason, correction_id))


def _effective_reanswers(conn, session_id):
    rows = conn.execute("""
        SELECT DISTINCT ON (reanswer.turn_id)
            reanswer.turn_id, reanswer.id AS reanswer_id, reanswer.correction_id,
            reanswer.venue_code, reanswer.topic, reanswer.audience, reanswer.outcome,
            reanswer.answer, correction.created_at AS corrected_at
        FROM turn_reanswers reanswer
        JOIN venue_corrections correction ON correction.id=reanswer.correction_id
        WHERE correction.conversation_id=%s AND correction.status='completed'
        ORDER BY reanswer.turn_id, correction.id DESC
    """, (session_id,)).fetchall()
    return {row["turn_id"]: row for row in rows}


def _reanswer_citations(conn, reanswer_ids):
    if not reanswer_ids:
        return {}
    rows = conn.execute(f"""
        SELECT citation.reanswer_id, citation.ordinal, {REVISION_FIELDS}
        FROM reanswer_citations citation
        JOIN policy_revisions revision ON revision.id=citation.revision_id
        JOIN policy_documents document ON document.code=revision.document_code
        WHERE citation.reanswer_id = ANY(%s)
        ORDER BY citation.reanswer_id, citation.ordinal
    """, (reanswer_ids,)).fetchall()
    grouped = {}
    for row in rows:
        grouped.setdefault(row["reanswer_id"], []).append(row)
    return grouped


def _original_citations_bulk(conn, session_id):
    rows = conn.execute(f"""
        SELECT citation.turn_id, citation.ordinal, {REVISION_FIELDS}
        FROM turn_citations citation
        JOIN conversation_turns turn ON turn.id=citation.turn_id
        JOIN policy_revisions revision ON revision.id=citation.revision_id
        JOIN policy_documents document ON document.code=revision.document_code
        WHERE turn.conversation_id=%s
        ORDER BY citation.turn_id, citation.ordinal
    """, (session_id,)).fetchall()
    grouped = {}
    for row in rows:
        grouped.setdefault(row["turn_id"], []).append(row)
    return grouped


def _correction_states(conn, session_id):
    return conn.execute("""
        SELECT id, target_turn_id, wrong_venue_code, correct_venue_code, status,
               failure_reason, created_at, completed_at
        FROM venue_corrections WHERE conversation_id=%s ORDER BY id
    """, (session_id,)).fetchall()


def effective_transcript(conn, session, include_original=False):
    session_id = session["id"]
    turns = conn.execute("""
        SELECT * FROM conversation_turns WHERE conversation_id=%s ORDER BY id
    """, (session_id,)).fetchall()
    open_correction = pending_correction(conn, session_id)
    # Until every reanswer is in place the session interface keeps serving the original answers.
    effective = {} if open_correction is not None else _effective_reanswers(conn, session_id)
    citations_by_reanswer = _reanswer_citations(
        conn, [row["reanswer_id"] for row in effective.values()]
    )
    original_citations = _original_citations_bulk(conn, session_id)

    assembled = []
    for turn in turns:
        view = dict(turn)
        reanswer = effective.get(turn["id"])
        view["answer_version"] = "original"
        view["correction_id"] = None
        view["corrected_at"] = None
        if reanswer is not None:
            view.update({
                "venue_code": reanswer["venue_code"],
                "topic": reanswer["topic"],
                "audience": reanswer["audience"],
                "outcome": reanswer["outcome"],
                "answer": reanswer["answer"],
                "answer_version": "corrected",
                "correction_id": reanswer["correction_id"],
                "corrected_at": reanswer["corrected_at"],
            })
            view["citations"] = citations_by_reanswer.get(reanswer["reanswer_id"], [])
        else:
            view["citations"] = original_citations.get(turn["id"], [])
        assembled.append(view)

    payload = {
        "session": session,
        "turns": assembled,
        "corrections": _correction_states(conn, session_id),
    }
    if include_original:
        payload["original_turns"] = [
            {**turn, "citations": original_citations.get(turn["id"], [])} for turn in turns
        ]
    return payload


def original_transcript(conn, session):
    turns = conn.execute("""
        SELECT * FROM conversation_turns WHERE conversation_id=%s ORDER BY id
    """, (session["id"],)).fetchall()
    original_citations = _original_citations_bulk(conn, session["id"])
    return {
        "session": session,
        "turns": [
            {**turn, "citations": original_citations.get(turn["id"], [])} for turn in turns
        ],
    }
