from core.errors import DomainError
from domain.conversations import respond


def run(conn, kind, payload):
    if kind != "swimdesk:answer":
        raise DomainError(400, "未知的泳馆服务台任务")
    return respond(conn, payload["session_id"], payload["question"])
