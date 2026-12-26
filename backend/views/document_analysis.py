"""Vue T14 : demandes de résumé et de classification."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class DocumentRequest(BaseModel):
    version_id: UUID


class SummaryRequest(DocumentRequest):
    first_page: Annotated[int, Field(strict=True, ge=1)] | None = None
    last_page: Annotated[int, Field(strict=True, ge=1)] | None = None

    @model_validator(mode="after")
    def valid_range(self):
        if self.first_page and self.last_page and self.first_page > self.last_page:
            raise ValueError("La première page doit précéder la dernière.")
        return self
