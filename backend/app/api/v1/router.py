from fastapi import APIRouter

router = APIRouter()


@router.get("/")
async def read_api_root() -> dict[str, object]:
    return {
        "success": True,
        "data": {
            "service": "AeroVista API",
            "version": "v1",
        },
        "meta": {},
    }