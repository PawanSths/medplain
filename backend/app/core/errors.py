"""Errors that are safe to show. Messages never contain document content."""
from __future__ import annotations


class AppError(Exception):
    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(code)
        self.code = code
        self.message = message
        self.status = status


def not_found(what: str = "item") -> AppError:
    return AppError("not_found", f"We could not find that {what}.", 404)
