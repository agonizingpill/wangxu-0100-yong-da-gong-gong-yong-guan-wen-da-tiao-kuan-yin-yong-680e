from datetime import date

VENUES = [("WEST", "河西游泳馆", "栖原河西片区"), ("EAST", "榆台游泳馆", "栖原榆台片区")]
ALIASES = [("WEST", "河西馆"), ("EAST", "榆台馆"), ("WEST", "滨水馆"), ("EAST", "滨水馆")]
DOCUMENTS = [
    ("WEST-ANN", "WEST", "河西夏季服务公告", "河西游泳馆办公室", 5),
    ("WEST-DESK", "WEST", "河西服务窗口公示条", "栖原运动服务台", 5),
    ("EAST-ANN", "EAST", "榆台六月试运行公告", "榆台游泳馆办公室", 5),
]
JULY = date(2026, 7, 1)
AUGUST = date(2026, 8, 1)
JUNE = date(2026, 6, 1)
CLAUSES = [
    ("WEST-ANN", "2026.07", "T1", "ticket", "general", JULY, AUGUST, "普通访客单次票 30 元，人工窗口购票。"),
    ("WEST-ANN", "2026.07", "T2", "ticket", "student", JULY, AUGUST, "学生单次票 18 元，持学生证到人工窗口购票。"),
    ("WEST-ANN", "2026.07", "H1", "hours", "general", JULY, AUGUST, "每周二至周日 10:00 开门，20:00 停止入场。"),
    ("WEST-ANN", "2026.07", "E1", "entry", "member", JULY, AUGUST, "会员请在前台出示本馆电子年卡。"),
    ("EAST-ANN", "2026.06", "H1", "hours", "general", JUNE, JULY, "每周二至周六 13:00 开门，18:00 结束。"),
]


def seed(conn):
    with conn.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO swim_venues(code,label,district) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING
        """, VENUES)
        cursor.executemany("""
            INSERT INTO venue_aliases(venue_code,alias) VALUES (%s,%s) ON CONFLICT DO NOTHING
        """, ALIASES)
        cursor.executemany("""
            INSERT INTO policy_documents(code,venue_code,title,issuer,priority)
            VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING
        """, DOCUMENTS)
        cursor.executemany("""
            INSERT INTO policy_revisions(
                document_code,edition,section,topic,audience,effective_from,effective_to,excerpt,
                state,publisher,published_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'published','seed','2026-05-20T00:00:00Z')
            ON CONFLICT DO NOTHING
        """, CLAUSES)
