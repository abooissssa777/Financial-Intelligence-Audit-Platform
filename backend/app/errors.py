from fastapi import HTTPException


def fail(status: int, code: str, /, **params) -> HTTPException:
    """Errors carry a stable code; the interface owns the Arabic and English wording."""
    return HTTPException(status, detail={"code": code, "params": params})
