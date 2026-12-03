from datetime import date

from fastapi import APIRouter, Depends, Path, Query

from core.access import allow
from core.db import transaction
from domain import archive, editorial, venues
from domain.contracts import Code, DraftInput

router = APIRouter(tags=["场馆与政策"])


@router.get("/venues")
def venue_catalog(_=Depends(allow())):
    with transaction() as conn:
        return {"venues": venues.list_venues(conn)}


@router.get("/venues/{code}/policies")
def in_force(code: Code, as_of: date = Query(), _=Depends(allow())):
    with transaction() as conn:
        return archive.browse_venue(conn, code, as_of)


@router.get("/policy-documents")
def policy_catalog(_=Depends(allow())):
    with transaction() as conn:
        return {"documents": archive.list_documents(conn)}


@router.get("/policy-revisions/drafts")
def drafts(_=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return {"drafts": archive.list_drafts(conn)}


@router.post("/policy-revisions", status_code=201)
def new_revision(body: DraftInput, _=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return editorial.add_revision(conn, body)


@router.post("/policy-revisions/{revision_id}/publish")
def publish(revision_id: int = Path(gt=0), user=Depends(allow("admin"))):
    with transaction() as conn:
        return editorial.publish(conn, revision_id, user["username"])
