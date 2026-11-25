from fastapi import APIRouter, HTTPException, Request

router = APIRouter(tags=["health"])


@router.get("/health")
def health(request: Request) -> dict[str, str]:
    if not request.app.state.database.is_ready():
        raise HTTPException(status_code=503, detail="database is unavailable")
    return {"status": "ok"}
