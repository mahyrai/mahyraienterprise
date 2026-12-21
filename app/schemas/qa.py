"""Pydantic schemas for modules, scenarios, steps, vars, runs, and evidence."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ModuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    slug: str = Field(min_length=1, max_length=64)
    description: str | None = None
    sort_order: int = 0


class ModuleOut(BaseModel):
    id: str
    workspace_id: str
    name: str
    slug: str
    description: str | None
    sort_order: int
    created_at: datetime

    model_config = {"from_attributes": True}


class TestStepIn(BaseModel):
    step_order: int = Field(ge=1)
    keyword: str = Field(min_length=1, max_length=64)
    target: str | None = None
    value: str | None = None
    options_json: dict[str, Any] | None = None
    is_validation: bool = False


class TestStepOut(TestStepIn):
    id: str
    scenario_id: str

    model_config = {"from_attributes": True}


class TestVarIn(BaseModel):
    env: Literal["dev", "stg"] = "dev"
    key: str = Field(min_length=1, max_length=128)
    value: str | None = None
    field_type: Literal["text", "select", "checkbox", "secret"] = "text"
    options_json: dict[str, Any] | None = None


class TestVarOut(TestVarIn):
    id: str
    scenario_id: str | None

    model_config = {"from_attributes": True}


class ScenarioCreate(BaseModel):
    module_id: str
    suite_id: str | None = None
    code: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=255)
    type: Literal["tc", "suite"] = "tc"
    status: Literal["draft", "active", "disabled"] = "draft"
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    target_type: Literal["web", "api", "db", "mobile"] = "web"
    target_ref: str | None = None
    expected_result: str | None = None
    steps: list[TestStepIn] = Field(default_factory=list)
    vars: list[TestVarIn] = Field(default_factory=list)


class ScenarioUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    suite_id: str | None = None
    status: Literal["draft", "active", "disabled"] | None = None
    priority: Literal["low", "medium", "high", "critical"] | None = None
    target_type: Literal["web", "api", "db", "mobile"] | None = None
    target_ref: str | None = None
    expected_result: str | None = None


class ScenarioOut(BaseModel):
    id: str
    workspace_id: str
    module_id: str
    suite_id: str | None
    code: str
    title: str
    type: str
    status: str
    priority: str
    target_type: str
    target_ref: str | None
    expected_result: str | None
    ever_passed: bool
    last_passed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    steps: list[TestStepOut] = Field(default_factory=list)
    vars: list[TestVarOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class RunTriggerRequest(BaseModel):
    scenario_id: str
    env: Literal["dev", "stg"] = "dev"
    device_id: str | None = None
    vars_override: dict[str, Any] = Field(default_factory=dict)
    allow_destructive: bool = False
    triggered_by: Literal["ui", "cli"] = "ui"


class RunResultOut(BaseModel):
    id: str
    run_id: str
    scenario_id: str
    status: str
    failure_kind: str
    duration_ms: int | None
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None

    model_config = {"from_attributes": True}


class RunOut(BaseModel):
    id: str
    workspace_id: str
    scenario_id: str
    triggered_by: str
    env: str
    target_type: str
    device_id: str | None
    vars_override_json: dict[str, Any] | None
    status: str
    failure_kind: str
    error_message: str | None
    video_path: str | None
    report_path: str | None
    started_at: datetime | None
    finished_at: datetime | None
    results: list[RunResultOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class EvidenceOut(BaseModel):
    id: str
    run_id: str
    run_result_id: str | None
    kind: str
    label: str | None
    file_path: str
    mime_type: str | None
    size_bytes: int | None
    created_at: datetime

    model_config = {"from_attributes": True}
