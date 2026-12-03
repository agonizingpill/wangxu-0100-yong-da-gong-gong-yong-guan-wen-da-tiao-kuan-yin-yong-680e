from core.errors import DomainError
from domain import corrections
from domain.conversations import respond


def run(conn, kind, payload):
    if kind == "swimdesk:answer":
        return respond(conn, payload["session_id"], payload["question"])
    if kind == corrections.CORRECTION_KIND:
        correction_id = payload["correction_id"]
        try:
            return corrections.run_correction(correction_id)
        except DomainError as exc:
            corrections.mark_failed(correction_id, exc.detail)
            raise
        except Exception as exc:
            corrections.mark_failed(correction_id, "Internal calculation error")
            raise exc
    raise DomainError(400, "未知的泳馆服务台任务")
