from fastapi import APIRouter, Depends
from psycopg.types.json import Jsonb

from core.access import allow
from core.db import transaction
from core.errors import DomainError

router = APIRouter(tags=["Worker"])
JOB_FIELDS = "id, kind, status, result, error, created_at, completed_at"
RETRY_WAIT_SECONDS = 1.0


def enqueue(conn, kind: str, payload: dict, delay_seconds: float = 0.0) -> dict:
    return conn.execute(
        "INSERT INTO jobs (kind,payload,not_before) "
        "VALUES (%s,%s,now()+%s * interval '1 second') RETURNING id, kind, status",
        (kind, Jsonb(payload), delay_seconds),
    ).fetchone()


@router.get("/jobs/{job_id}")
def detail(job_id: int, _user=Depends(allow())):
    with transaction() as conn:
        row = conn.execute(
            f"SELECT {JOB_FIELDS} FROM jobs WHERE id=%s", (job_id,)
        ).fetchone()
    if row is None:
        raise DomainError(404, "Job not found")
    return row
