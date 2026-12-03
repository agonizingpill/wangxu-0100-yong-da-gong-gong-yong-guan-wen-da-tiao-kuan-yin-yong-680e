from fastapi import APIRouter, Depends, Path, Query

from core import jobs
from core.access import allow
from core.db import transaction
from domain import conversations, corrections
from domain.contracts import CorrectionInput, QuestionInput, SessionInput

router = APIRouter(prefix="/sessions", tags=["服务台会话"])


@router.get("")
def sessions(_=Depends(allow())):
    with transaction() as conn:
        return {"sessions": conversations.list_sessions(conn)}


@router.post("", status_code=201)
def open_session(body: SessionInput, user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return conversations.create(conn, body.as_of, user["username"])


# Static sub-paths must be registered before the parameterised "/{session_id}" routes.
@router.get("/venue-corrections")
def all_corrections(_=Depends(allow())):
    with transaction() as conn:
        return {"corrections": corrections.list_corrections(conn)}


@router.post("/venue-corrections/{correction_id}/retry", status_code=202)
def retry_correction(correction_id: int = Path(gt=0), _=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        correction, queued = corrections.retry(conn, correction_id)
    return {"requeued": queued, "correction": correction}


@router.get("/venue-corrections/{correction_id}")
def correction_detail(correction_id: int = Path(gt=0), _=Depends(allow())):
    with transaction() as conn:
        return corrections.get_correction(conn, correction_id)


@router.get("/{session_id}")
def session_history(
    session_id: int = Path(gt=0),
    include_original: bool = Query(default=False),
    _=Depends(allow()),
):
    with transaction() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        return conversations.transcript(conn, session_id, include_original=include_original)


@router.get("/{session_id}/original")
def session_original(session_id: int = Path(gt=0), _=Depends(allow())):
    with transaction() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        return conversations.original_transcript(conn, session_id)


@router.get("/{session_id}/venue-corrections")
def session_corrections(session_id: int = Path(gt=0), _=Depends(allow())):
    with transaction() as conn:
        return {"corrections": corrections.list_corrections(conn, session_id)}


@router.post("/{session_id}/venue-corrections", status_code=202)
def submit_correction(
    body: CorrectionInput,
    session_id: int = Path(gt=0),
    user=Depends(allow("operator", "admin")),
):
    with transaction() as conn:
        correction, created = corrections.submit(conn, session_id, body, user["username"])
    return {"accepted": created, "correction": correction}


@router.post("/{session_id}/messages", status_code=202)
def ask(body: QuestionInput, session_id: int = Path(gt=0), _=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        conversations.require_session(conn, session_id)
        # A follow-up filed while a correction is open is accepted together with the
        # correction, but its job starts blocked; the worker keeps re-arming the delay
        # until the correction completes, then answers it against the corrected chain.
        delay = jobs.RETRY_WAIT_SECONDS if corrections.pending_correction(conn, session_id) else 0.0
        return jobs.enqueue(
            conn, "swimdesk:answer", {"session_id": session_id, "question": body.text},
            delay_seconds=delay,
        )
