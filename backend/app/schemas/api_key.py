from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints


class ApiKeyCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ApiKey(BaseModel):
    id: int
    name: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None = None

    class Config:
        from_attributes = True


class ApiKeyCreated(ApiKey):
    """Returned once, on creation. The full key can't be retrieved again."""

    key: str
