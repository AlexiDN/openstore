from uuid import UUID

from pydantic import BaseModel


class Flow(BaseModel):
    pk: UUID
    slug: str
    name: str


class PaginatedFlowList(BaseModel):
    results: list[Flow] = []
