"""Generic website integration contract; no payments or order mutations."""
from typing import Literal, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class LineAccessRequest(BaseModel):
    mode: Literal["default", "selected"]
    line_ids: list[str] = Field(max_length=512)
    expected_revision: str
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def valid_selection(self):
        if (self.mode == "selected") != bool(self.line_ids) or len(self.line_ids) != len(set(self.line_ids)):
            raise ValueError("Use unique lines in selected mode and an empty list in default mode")
        for key in [self.expected_revision, *self.line_ids]:
            if str(UUID(key)) != key:
                raise ValueError("Expected canonical UUID")
        return self


class SubscriptionLine(BaseModel):
    line_id: str
    kind: Literal["main", "public", "restricted"]
    node_id: Optional[int]
    label: str
    inbound_tag: str
    reason: Optional[Literal["grant", "disabled", "unsupported"]]


class LineAccessResult(BaseModel):
    capability: Literal["user-line-access-v1"]
    username: str
    mode: Literal["default", "selected"]
    revision: str
    line_ids: list[str]
    lines: list[SubscriptionLine]
    unavailable_count: int
    sync_state: Literal["synced", "pending", "error"]
    pending_targets: list[int | Literal["main"]]
    failed_targets: list[int | Literal["main"]]


class DedicatedAccessRequest(BaseModel):
    operation_id: str
    external_reference: Optional[str] = Field(None, min_length=1, max_length=128)
    model_config = ConfigDict(extra="forbid")

    @field_validator("operation_id")
    @classmethod
    def canonical_uuid(cls, value):
        if str(UUID(value)) != value:
            raise ValueError("Use a canonical lowercase UUID")
        return value


class NodeAccessRequest(BaseModel):
    access_mode: Literal["public", "restricted"]
    confirm_public_access: bool = False
    model_config = ConfigDict(extra="forbid")


class DedicatedAccessResult(BaseModel):
    node_id: int
    username: str
    granted: bool
    effective: bool
    sync_state: Literal["synced", "pending", "error"]
    policy_revision: int
    applied_revision: Optional[int] = None
    operation_id: Optional[str] = None
    requested_granted: Optional[bool] = None
    external_reference: Optional[str] = None
    detail: Optional[str] = None
