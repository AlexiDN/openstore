from uuid import UUID

from pydantic import BaseModel


class ScopeMappingRequest(BaseModel):
    name: str
    expression: str
    scope_name: str
    managed: str | None = None
    description: str | None = None


class ScopeMapping(ScopeMappingRequest):
    pk: UUID


class PaginatedScopeMappingList(BaseModel):
    results: list[ScopeMapping] = []
