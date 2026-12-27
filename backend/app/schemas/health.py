"""Responses of the health and system status endpoints."""

from typing import Literal

from pydantic import BaseModel


class LivenessOut(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    environment: str


class DatabaseHealth(BaseModel):
    status: Literal["up", "down"]
    version: str | None = None
    latency_ms: float | None = None
    error: str | None = None


class ReadinessOut(BaseModel):
    status: Literal["ready", "degraded"]
    databases: dict[str, DatabaseHealth]


class SystemStatusOut(BaseModel):
    environment: str
    business_timezone: str
    llm_configured: bool
    langsmith_configured: bool
    # Documents stored in each MongoDB collection
    mongo_documents: dict[str, int]
