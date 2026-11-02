from enum import StrEnum
from pydantic import BaseModel


class TaskStatus(StrEnum):
    SUCCESS = "success"
    FAILURE = "failure"


class TaskResponse(BaseModel):
    status: TaskStatus
    details: str = ""
