import base64
import json
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ProductCursor(BaseModel):
    """Opaque cursor anchor: last seen (created_at, id) plus optional category filter."""

    created_at: datetime
    id: UUID
    category: str | None = Field(default=None)


def encode_cursor(cursor: ProductCursor) -> str:
    payload = cursor.model_dump(mode="json")
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_cursor(token: str) -> ProductCursor:
    try:
        raw = base64.urlsafe_b64decode(token.encode("ascii"))
        payload = json.loads(raw.decode("utf-8"))
        return ProductCursor.model_validate(payload)
    except (ValueError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid cursor token") from exc
