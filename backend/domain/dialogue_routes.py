from fastapi import APIRouter, Depends, Path

from core.access import allow
from core.db import transaction
from core.jobs import enqueue
from domain import conversations
from domain.contracts import QuestionInput, SessionInput

router = APIRouter(prefix="/sessions", tags=["服务台会话"])


@router.get("")
def sessions(_=Depends(allow())):
    with transaction() as conn:
        return {"sessions": conversations.list_sessions(conn)}


@router.post("", status_code=201)
def open_session(body: SessionInput, user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return conversations.create(conn, body.as_of, user["username"])


@router.get("/{session_id}")
def session_history(session_id: int = Path(gt=0), _=Depends(allow())):
    with transaction() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        return conversations.transcript(conn, session_id)


@router.post("/{session_id}/messages", status_code=202)
def ask(body: QuestionInput, session_id: int = Path(gt=0), _=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        conversations.require_session(conn, session_id)
        return enqueue(conn, "swimdesk:answer", {"session_id": session_id, "question": body.text})
