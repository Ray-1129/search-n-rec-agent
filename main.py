from fastapi import FastAPI
from fastapi.responses import FileResponse
from pathlib import Path
from backend.agent_search import router as agent_router
from backend.image_search import router as image_router
from backend.product_rag import router as product_rag_router
from backend.rerank import router as rerank_router
from backend.query_enhancement import router as enhancement_router
from backend.query import router as query_router
from backend.recall import router as recall_router
from backend.vector import router as vector_router
from backend.search import router as search_router
from backend.compare import router as compare_router
from backend.auth import router as auth_router, AuthMiddleware
from backend.task4 import router as task4_router
from backend.metrics import router as metrics_router, MetricsMiddleware
from backend.recommendation_export import router as export_router
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app):
    from retrieval.search_cache import get_search_cache
    cache = get_search_cache()
    try:
        yield
    finally:
        cache.close()

app = FastAPI(
    lifespan=lifespan,
    title="Search & Recommendation Optimization Agent",
    description="电商搜索推荐项目：需求理解、Query 改写与基础召回。",
    version="0.1.0",
)

from backend.safety import SafetyMiddleware
app.add_middleware(SafetyMiddleware)
app.add_middleware(AuthMiddleware)
app.add_middleware(MetricsMiddleware)
app.include_router(auth_router)


@app.exception_handler(RequestValidationError)
async def safe_validation_error(request, exc):
    # Pydantic's default error includes raw inputs, including passwords.
    return JSONResponse(status_code=422, content={'detail': [
        {'loc': list(error['loc']), 'msg': error['msg'], 'type': error['type']}
        for error in exc.errors()]})


app.include_router(agent_router)
app.include_router(image_router)
app.include_router(query_router)
app.include_router(product_rag_router)
app.include_router(rerank_router)
app.include_router(enhancement_router)
app.include_router(recall_router)
app.include_router(vector_router)
app.include_router(search_router)
app.include_router(compare_router)
app.include_router(task4_router)
app.include_router(metrics_router)
app.include_router(export_router)


@app.get("/", include_in_schema=False)
def user_page():
    return FileResponse(Path(__file__).parent / "backend/static/agent.html")


@app.get("/api/info")
def root() -> dict[str, str]:
    return {"name": "search-n-rec-agent", "version": "0.1.0", "docs": "/docs"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
