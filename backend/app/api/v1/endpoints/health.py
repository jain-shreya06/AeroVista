from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def read_health() -> dict[str, object]:
    return {
        "success": True,
        "data": {
            "status": "healthy",
        },
        "meta": {},
    }
