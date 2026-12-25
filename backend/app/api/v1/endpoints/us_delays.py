from fastapi import APIRouter

router = APIRouter(
    prefix="/us-delays",
    tags=["US Delay Intelligence"],
)
