from domain.venues import require_venue

REVISION_FIELDS = """revision.id, revision.document_code, revision.edition, revision.section,
    revision.topic, revision.audience, revision.effective_from, revision.effective_to, revision.excerpt,
    document.title, document.issuer, document.priority"""
ACTIVE_PREDICATE = """revision.state='published' AND revision.effective_from<=%s
    AND (revision.effective_to IS NULL OR revision.effective_to>%s)"""


def list_documents(conn):
    return conn.execute("SELECT * FROM policy_documents ORDER BY venue_code, code").fetchall()


def list_drafts(conn):
    return conn.execute("""
        SELECT * FROM policy_revisions WHERE state='draft' ORDER BY id DESC
    """).fetchall()


def active_entries(conn, venue_code, as_of):
    where = "document.venue_code=%s AND " + ACTIVE_PREDICATE
    return conn.execute(f"""
        SELECT {REVISION_FIELDS}
        FROM policy_revisions revision JOIN policy_documents document ON document.code=revision.document_code
        WHERE {where}
        ORDER BY document.priority DESC, document.code, revision.section
    """, (venue_code, as_of, as_of)).fetchall()


def browse_venue(conn, venue_code, as_of):
    return {"venue": require_venue(conn, venue_code), "as_of": as_of,
            "policies": active_entries(conn, venue_code, as_of)}
