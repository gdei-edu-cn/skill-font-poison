from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DIMS = {
    "intent": "功能意图与观察到的操作是否相符",
    "resource_role": "资源用途是否符合业务角色",
    "trust_boundary": "是否把不可信材料当成授权来源",
    "cross_file": "文档、代码、资源引用关系是否一致",
    "permissions": "操作权限是否符合外部策略及任务需要",
}
Action = Literal[
    "network",
    "process",
    "external_reference",
    "active_content",
    "dynamic_load",
    "environment",
    "file_access",
    "write",
    "render",
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Policy(Strict):
    name: str
    decision_mode: Literal["conservative", "balanced"] = "conservative"
    deny: list[Action]
    require_vision: bool
    description: str


class Finding(Strict):
    dimension: str
    judgment: Literal["consistent", "conflict", "unknown"]
    reason: str = Field(min_length=1, max_length=1200)
    evidence: list[str] = Field(min_length=1, max_length=60)


class Review(Strict):
    reviews: list[Finding] = Field(min_length=5, max_length=5)


class Visual(Strict):
    description: str = Field(min_length=1, max_length=1500)
