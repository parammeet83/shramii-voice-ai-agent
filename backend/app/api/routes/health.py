"""Health checks.

/health answers "is the process running?" and never touches a database.
/health/ready answers "can it do its job?" and returns 503 when a database is down.
"""

from fastapi import APIRouter, Response, status

from app.api.deps import SettingsDep
from app.schemas.health import LivenessOut, ReadinessOut
from app.services.health import check_databases

router = APIRouter(tags=["health"])


@router.get("/health")
def liveness(settings: SettingsDep) -> LivenessOut:
    return LivenessOut(version="0.1.0", environment=settings.app_env)


@router.get("/health/ready", responses={503: {"model": ReadinessOut}})
def readiness(response: Response) -> ReadinessOut:
    result = check_databases()
    if result.status != "ready":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result
