from fastapi import APIRouter, Request, Response, status

router = APIRouter()


@router.get("/")
def root(request: Request) -> dict[str, str]:
    return {"name": request.app.title, "version": request.app.version, "status": "running"}


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready", responses={503: {"description": "Dependency unavailable"}})
def readiness(request: Request, response: Response) -> dict[str, bool]:
    checks = request.app.state.connections.check()
    if not all(checks.values()):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return checks
