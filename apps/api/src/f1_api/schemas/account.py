from typing import Literal

from pydantic import BaseModel

EXPORT_FILENAME = "f1-insight-hub-export.json"


class DeletionOut(BaseModel):
    status: Literal["pending_deletion"]
