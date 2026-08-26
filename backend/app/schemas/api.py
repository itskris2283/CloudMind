from typing import Any, Dict, List, Optional
from app.utils import serialize


def api_response(
    data: Any = None,
    message: Optional[str] = None,
    success: bool = True,
) -> dict:
    result = {"success": success, "data": data}
    if message:
        result["message"] = message
    return serialize(result)


def paginated_response(
    data: List[Any] = [],
    total: int = 0,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    total_pages = max(0, (total + page_size - 1) // page_size) if page_size > 0 else 0
    result = {
        "success": True,
        "data": data,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }
    return serialize(result)


def error_response(
    code: str = "INTERNAL_ERROR", message: str = "Internal server error"
) -> dict:
    return serialize({"success": False, "error": {"code": code, "message": message}})


class HealthResponse:
    pass
