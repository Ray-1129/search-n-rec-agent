from pathlib import Path
from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter()

@router.get("/compare", include_in_schema=False)
def compare_page():
    return FileResponse(Path(__file__).parent / "static" / "compare.html")
