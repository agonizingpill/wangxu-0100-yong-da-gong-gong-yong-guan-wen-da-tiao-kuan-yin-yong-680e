from core.errors import DomainError


def list_venues(conn):
    return conn.execute("""
        SELECT venue.*, array(SELECT alias FROM venue_aliases WHERE venue_code=venue.code ORDER BY alias) AS aliases
        FROM swim_venues venue ORDER BY venue.code
    """).fetchall()


def require_venue(conn, code):
    venue = conn.execute("SELECT * FROM swim_venues WHERE code=%s", (code,)).fetchone()
    if venue is None:
        raise DomainError(404, "没有这座场馆")
    return venue
