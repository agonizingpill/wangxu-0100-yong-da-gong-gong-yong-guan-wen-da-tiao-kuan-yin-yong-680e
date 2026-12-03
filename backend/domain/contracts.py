from datetime import date
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Code = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9-]{1,31}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=48)]


class Topic(StrEnum):
    HOURS = "hours"
    TICKET = "ticket"
    ENTRY = "entry"


class Audience(StrEnum):
    GENERAL = "general"
    STUDENT = "student"
    MEMBER = "member"


class DraftInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_code: Code
    edition: Label
    section: Label
    topic: Topic
    audience: Audience
    effective_from: date
    effective_to: date | None = None
    excerpt: Text

    @model_validator(mode="after")
    def valid_interval(self):
        if self.effective_to is not None and self.effective_to <= self.effective_from:
            raise ValueError("失效日必须晚于生效日")
        return self


class SessionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    as_of: date


class QuestionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: Text


class CorrectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_turn_id: int = Field(gt=0)
    correct_venue_code: Code
