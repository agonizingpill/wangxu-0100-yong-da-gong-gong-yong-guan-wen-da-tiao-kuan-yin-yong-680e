"""Integration tests for venue corrections and reanswers.

These tests talk to the domain modules directly (no HTTP), using the same
PostgreSQL the app uses. They need DATABASE_URL; see tests/conftest.py.
Domain modules are imported inside the helpers because importing core.config
requires the runtime environment variables to exist.
"""
from datetime import date, datetime, timezone

import pytest


def _venue_code(conn, label_fragment):
    from domain.venues import list_venues

    for venue in list_venues(conn):
        if label_fragment in venue["label"]:
            return venue["code"]
    raise KeyError(label_fragment)


def _answer_turn(db, session_id, question):
    from domain import conversations

    with db() as conn:
        return conversations.respond(conn, session_id, question)


def _open(db, as_of=date(2026, 7, 20)):
    from domain import conversations

    with db() as conn:
        return conversations.create(conn, as_of, "operator")["id"]


def _turns(db, session_id):
    from domain import conversations

    with db() as conn:
        return conversations.transcript(conn, session_id)["turns"]


def _first_turn_id(db, sid):
    from domain import conversations

    with db() as conn:
        return conversations.transcript(conn, sid)["turns"][0]["id"]


def test_correction_reattaches_chain_and_keeps_originals(db):
    from domain import conversations, corrections
    from domain.contracts import CorrectionInput

    sid = _open(db)
    _answer_turn(db, sid, "学生票多少钱")
    _answer_turn(db, sid, "滨水馆")
    _answer_turn(db, sid, "河西馆 学生")
    _answer_turn(db, sid, "那开放时段呢")
    turns = _turns(db, sid)
    west = turns[2]["venue_code"]
    with db() as conn:
        east = _venue_code(conn, "榆台")

    with db() as conn:
        correction, created = corrections.submit(
            conn, sid, CorrectionInput(target_turn_id=turns[2]["id"], correct_venue_code=east),
            "operator",
        )
        assert created is True
    corrections.run_correction(correction["id"])

    corrected = _turns(db, sid)
    assert corrected[2]["answer_version"] == "corrected"
    assert corrected[2]["venue_code"] == east
    assert corrected[3]["answer_version"] == "corrected"
    assert corrected[3]["venue_code"] == east
    # EAST has no July 2026 clauses in the demo seed.
    assert corrected[2]["outcome"] == "no_evidence"
    assert corrected[2]["citations"] == []
    # Clarification turns are never rewritten.
    assert corrected[0]["answer_version"] == "original"
    assert corrected[1]["answer_version"] == "original"

    with db() as conn:
        original = conversations.original_transcript(conn, sid)["turns"]
    assert original[2]["venue_code"] == west
    assert "18 元" in original[2]["answer"]
    assert original[2]["citations"][0]["section"] == "T2"


def test_explicit_venue_later_turn_stops_the_chain(db):
    from domain import corrections
    from domain.contracts import CorrectionInput

    sid = _open(db)
    _answer_turn(db, sid, "河西馆学生票多少钱")
    _answer_turn(db, sid, "那榆台馆呢")
    _answer_turn(db, sid, "票怎么买")
    with db() as conn:
        east = _venue_code(conn, "榆台")
        first_id = _first_turn_id(db, sid)
        correction, _ = corrections.submit(
            conn, sid, CorrectionInput(target_turn_id=first_id, correct_venue_code=east),
            "operator",
        )
    corrections.run_correction(correction["id"])

    turns = _turns(db, sid)
    assert turns[0]["answer_version"] == "corrected"
    assert turns[1]["answer_version"] == "original"
    assert turns[2]["answer_version"] == "original"

    # The explicit-venue turn defines the current session slots; a later elliptical
    # follow-up must inherit that venue rather than the corrected early turn's venue.
    _answer_turn(db, sid, "学生票多少钱")
    turns = _turns(db, sid)
    assert turns[3]["venue_code"] == east
    assert turns[3]["answer_version"] == "original"


def test_pending_correction_blocks_followups_until_completed(db):
    from core.errors import RetryJob
    from domain import conversations, corrections
    from domain.contracts import CorrectionInput

    sid = _open(db)
    _answer_turn(db, sid, "河西馆学生票多少钱")
    with db() as conn:
        east = _venue_code(conn, "榆台")
        first_id = _first_turn_id(db, sid)
        corrections.submit(
            conn, sid, CorrectionInput(target_turn_id=first_id, correct_venue_code=east),
            "operator",
        )
        with pytest.raises(RetryJob):
            conversations.respond(conn, sid, "学生票呢")

    with db() as conn:
        assert corrections.pending_correction(conn, sid) is not None
        # Session view keeps the original answer while the correction is open.
        view = conversations.transcript(conn, sid)
        assert all(turn["answer_version"] == "original" for turn in view["turns"])


def test_resubmission_is_idempotent_and_conflicting_correction_rejected(db):
    from core.errors import DomainError
    from domain import corrections
    from domain.contracts import CorrectionInput

    sid = _open(db)
    _answer_turn(db, sid, "河西馆学生票多少钱")
    with db() as conn:
        east = _venue_code(conn, "榆台")
        first_id = _first_turn_id(db, sid)
        first, created = corrections.submit(
            conn, sid, CorrectionInput(target_turn_id=first_id, correct_venue_code=east),
            "operator",
        )
        assert created is True
        again, created_again = corrections.submit(
            conn, sid, CorrectionInput(target_turn_id=first_id, correct_venue_code=east),
            "operator",
        )
        assert created_again is False
        assert again["id"] == first["id"]
        with pytest.raises(DomainError) as conflict:
            corrections.submit(
                conn, sid,
                CorrectionInput(target_turn_id=first_id, correct_venue_code=first["wrong_venue_code"]),
                "operator",
            )
        assert conflict.value.status == 409


def test_interrupted_run_resumes_without_duplicates(db):
    from domain import conversations, corrections
    from domain.contracts import CorrectionInput

    sid = _open(db)
    _answer_turn(db, sid, "河西馆学生票多少钱")
    _answer_turn(db, sid, "那开放时段呢")
    with db() as conn:
        east = _venue_code(conn, "榆台")
        first = conversations.transcript(conn, sid)["turns"][0]
        correction, _ = corrections.submit(
            conn, sid, CorrectionInput(target_turn_id=first["id"], correct_venue_code=east),
            "operator",
        )
        # Simulate a crash after the first reanswer was committed.
        session = conversations.require_session(conn, sid)
        first_turn = conn.execute(
            "SELECT * FROM conversation_turns WHERE id=%s", (first["id"],)
        ).fetchone()
        slots = corrections.ReanswerSlots(east, first_turn["topic"], first_turn["audience"])
        corrections._write_reanswer(conn, first_turn, session, slots, correction, 1)

    result = corrections.run_correction(correction["id"])
    assert result["status"] == "completed"
    assert result["turns"] == 2
    with db() as conn:
        count = conn.execute(
            "SELECT count(*) AS n FROM turn_reanswers WHERE correction_id=%s",
            (correction["id"],),
        ).fetchone()["n"]
    assert count == 2
    assert all(turn["answer_version"] == "corrected" for turn in _turns(db, sid))


def test_reanswer_only_uses_clauses_published_before_question(db):
    from domain import corrections
    from domain.contracts import CorrectionInput

    sid = _open(db)
    _answer_turn(db, sid, "河西馆学生票多少钱")
    with db() as conn:
        east = _venue_code(conn, "榆台")
        first_id = _first_turn_id(db, sid)

    # Publish a new EAST student clause dated after the question was asked.
    with db() as conn:
        revision = conn.execute("""
            INSERT INTO policy_revisions(
                document_code,edition,section,topic,audience,
                effective_from,effective_to,excerpt,state,publisher,published_at)
            VALUES ('EAST-ANN','2026.07','T2','ticket','student',
                    '2026-07-01','2026-08-01','榆台学生单次票 22 元。','published','admin',
                    now() + interval '1 day')
            RETURNING id
        """).fetchone()
        new_revision = revision["id"]
        correction, _ = corrections.submit(
            conn, sid, CorrectionInput(target_turn_id=first_id, correct_venue_code=east),
            "operator",
        )
    corrections.run_correction(correction["id"])
    turns = _turns(db, sid)
    assert turns[0]["outcome"] == "no_evidence"
    assert turns[0]["citations"] == []

    # Backdate publication to before the question. Revert to WEST first so a fresh
    # correction back to EAST is accepted; it must now cite the backdated clause.
    with db() as conn:
        conn.execute(
            "UPDATE policy_revisions SET published_at=%s WHERE id=%s",
            (datetime(2020, 1, 1, tzinfo=timezone.utc), new_revision),
        )
        west = corrections.get_correction(conn, correction["id"])["wrong_venue_code"]
        revert, _ = corrections.submit(
            conn, sid, CorrectionInput(target_turn_id=first_id, correct_venue_code=west),
            "operator",
        )
    corrections.run_correction(revert["id"])
    with db() as conn:
        redo, _ = corrections.submit(
            conn, sid, CorrectionInput(target_turn_id=first_id, correct_venue_code=east),
            "operator",
        )
    corrections.run_correction(redo["id"])
    turns = _turns(db, sid)
    assert turns[0]["outcome"] == "answered"
    assert "22 元" in turns[0]["answer"]
    assert turns[0]["citations"][0]["id"] == new_revision


def test_a_second_correction_can_revert_to_original_venue(db):
    from domain import corrections
    from domain.contracts import CorrectionInput

    sid = _open(db)
    _answer_turn(db, sid, "河西馆学生票多少钱")
    _answer_turn(db, sid, "那开放时段呢")
    with db() as conn:
        east = _venue_code(conn, "榆台")
        first_id = _first_turn_id(db, sid)

    with db() as conn:
        first, created = corrections.submit(
            conn, sid, CorrectionInput(target_turn_id=first_id, correct_venue_code=east),
            "operator",
        )
        assert created and first["wrong_venue_code"] != east
    corrections.run_correction(first["id"])
    assert all(t["venue_code"] == east for t in _turns(db, sid))

    # Reverting to WEST must be allowed even though the stored original turn is WEST.
    with db() as conn:
        west = corrections.get_correction(conn, first["id"])["wrong_venue_code"]
        second, created = corrections.submit(
            conn, sid, CorrectionInput(target_turn_id=first_id, correct_venue_code=west),
            "operator",
        )
        assert created is True
        assert second["wrong_venue_code"] == east
    corrections.run_correction(second["id"])
    turns = _turns(db, sid)
    assert all(t["venue_code"] == west and t["answer_version"] == "corrected" for t in turns)
    assert "18 元" in turns[0]["answer"]

    # Asking for the venue already in effect is still rejected.
    with db() as conn:
        from core.errors import DomainError
        with pytest.raises(DomainError) as conflict:
            corrections.submit(
                conn, sid, CorrectionInput(target_turn_id=first_id, correct_venue_code=west),
                "operator",
            )
        assert conflict.value.status == 409


def test_failed_correction_can_retry_and_completes(db):
    from core.errors import DomainError
    from domain import corrections
    from domain.contracts import CorrectionInput

    sid = _open(db)
    _answer_turn(db, sid, "河西馆学生票多少钱")
    with db() as conn:
        east = _venue_code(conn, "榆台")
        first_id = _first_turn_id(db, sid)
        correction, _ = corrections.submit(
            conn, sid, CorrectionInput(target_turn_id=first_id, correct_venue_code=east),
            "operator",
        )
        cid = correction["id"]
    corrections.mark_failed(cid, "simulated failure")
    with db() as conn:
        retried, queued = corrections.retry(conn, cid)
        assert queued is True
        assert retried["status"] == "pending"
    corrections.run_correction(cid)
    with db() as conn:
        assert corrections.get_correction(conn, cid)["status"] == "completed"
        with pytest.raises(DomainError) as conflict:
            corrections.retry(conn, cid)
        assert conflict.value.status == 409
