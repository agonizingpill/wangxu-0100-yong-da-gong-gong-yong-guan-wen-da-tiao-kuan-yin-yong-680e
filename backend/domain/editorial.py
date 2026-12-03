from core.errors import DomainError


def add_revision(conn, body):
    params = body.model_dump()
    params["topic"], params["audience"] = body.topic.value, body.audience.value
    if conn.execute("SELECT 1 FROM policy_documents WHERE code=%s", (body.document_code,)).fetchone() is None:
        raise DomainError(404, "文件来源未登记")
    return conn.execute("""
        INSERT INTO policy_revisions(
            document_code,edition,section,topic,audience,effective_from,effective_to,excerpt)
        VALUES (
            %(document_code)s,%(edition)s,%(section)s,%(topic)s,%(audience)s,
            %(effective_from)s,%(effective_to)s,%(excerpt)s)
        RETURNING *
    """, params).fetchone()


def publish(conn, revision_id, publisher):
    row = conn.execute("SELECT * FROM policy_revisions WHERE id=%s FOR UPDATE", (revision_id,)).fetchone()
    if row is None:
        raise DomainError(404, "待发布条款不存在")
    if row["state"] != "draft":
        raise DomainError(409, "此条款已经发布")
    conn.execute("SELECT 1 FROM policy_documents WHERE code=%s FOR UPDATE", (row["document_code"],))
    overlap = conn.execute("""
        SELECT id FROM policy_revisions
        WHERE document_code=%(document_code)s AND topic=%(topic)s AND audience=%(audience)s
          AND state='published'
          AND daterange(effective_from,effective_to,'[)') &&
              daterange(%(effective_from)s::date,%(effective_to)s::date,'[)')
        LIMIT 1
    """, row).fetchone()
    if overlap:
        raise DomainError(409, "同一文件在该主题和对象已有生效期重叠的条款")
    return conn.execute("""
        UPDATE policy_revisions SET state='published',publisher=%s,published_at=now()
        WHERE id=%s RETURNING *
    """, (publisher, revision_id)).fetchone()
