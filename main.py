from fastapi import FastAPI
from backend.query import router as query_router

app = FastAPI(
    title="Search & Recommendation Optimization Agent",
    description="电商搜索推荐项目：需求理解与 Query 改写。",
    version="0.1.0",
)


app.include_router(query_router)


@app.get("/")
def root() -> dict[str, str]:
    return {"name": "search-n-rec-agent", "version": "0.1.0", "docs": "/docs"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
