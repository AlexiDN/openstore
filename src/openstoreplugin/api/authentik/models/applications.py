from pydantic import BaseModel, Field


class ApplicationRequest(BaseModel):
    name: str
    slug: str
    provider: int | None = None
    open_in_new_tab: bool | None = None
    meta_launch_url: str | None = None
    meta_icon: str | None = None
    meta_description: str | None = None
    meta_publisher: str | None = None
    group: str | None = None
    meta_hide: bool | None = None


class Application(ApplicationRequest):
    pk: str = Field(description="Application's UUID.")
    provider_obj: dict | None = None
    launch_url: str | None = None
