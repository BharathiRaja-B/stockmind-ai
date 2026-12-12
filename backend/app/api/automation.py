from fastapi import APIRouter

from app.automation.runner import get_status

router = APIRouter(prefix="/automation", tags=["automation"])


@router.get("/status")
def automation_status() -> dict:
    """Expose scheduler state and configured research universe; never exposes secrets."""
    return get_status()
