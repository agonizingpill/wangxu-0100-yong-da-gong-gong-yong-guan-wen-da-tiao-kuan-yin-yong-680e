from domain.venues import require_venue

REVISION_FIELDS = """revision.id, revision.document_code, revision.edition, revision.section,
    revision.topic, revision.audience, revision.effective_from, revision.effective_to, revision.excerpt,
    revision.published_at, document.title, document.issuer, document.priority"""
ACTIVE_PREDICATE = """revision.state='published' AND revision.effective_from<=%s
    AND (revision.effective_to IS NULL OR revision.effective_to>%s)"""
# Reanswers must only cite clauses that had already been published when the original
# question was asked: the half-open date window is the query date, published_at is the cutoff.
PUBLISHED_BY_CUTOFF = "revision.published_at IS NOT NULL AND revision.published_at<=%s"


def list_documents(conn):
    return conn.execute("SELECT * FROM policy_documents ORDER BY venue_code, code").fetchall()


def list_drafts(conn):
    return conn.execute("""
        SELECT * FROM policy_revisions WHERE state='draft' ORDER BY id DESC
    """).fetchall()


def active_entries(conn, venue_code, as_of, cutoff=None):
    where = "document.venue_code=%s AND " + ACTIVE_PREDICATE
    params = [venue_code, as_of, as_of]
    if cutoff is not None:
        where += " AND " + PUBLISHED_BY_CUTOFF
        params.append(cutoff)
    return conn.execute(f"""
        SELECT {REVISION_FIELDS}
        FROM policy_revisions revision JOIN policy_documents document ON document.code=revision.document_code
        WHERE {where}
        ORDER BY document.priority DESC, document.code, revision.section
    """, params).fetchall()


def browse_venue(conn, venue_code, as_of):
    return {"venue": require_venue(conn, venue_code), "as_of": as_of,
            "policies": active_entries(conn, venue_code, as_of)}
