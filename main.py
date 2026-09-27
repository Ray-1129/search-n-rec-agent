from fastapi import FastAPI
from backend.query import router as query_router
from backend.recall import router as recall_router
from backend.vector import router as vector_router
from backend.search import router as search_router

app = FastAPI(
    title="Search & Recommendation Optimization Agent",
    description="电商搜索推荐项目：需求理解、Query 改写与基础召回。",
    version="0.1.0",
)


app.include_router(query_router)
app.include_router(recall_router)
app.include_router(vector_router)
app.include_router(search_router)


@app.get("/")
def root() -> dict[str, str]:
    return {"name": "search-n-rec-agent", "version": "0.1.0", "docs": "/docs"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
