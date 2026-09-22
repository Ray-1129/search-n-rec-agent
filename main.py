from fastapi import FastAPI

app = FastAPI(
    title="Search & Recommendation Optimization Agent",
    description="电商搜索推荐项目：Week 1 基础工程。",
    version="0.1.0",
)


@app.get("/")
def root() -> dict[str, str]:
    return {"name": "search-n-rec-agent", "version": "0.1.0", "docs": "/docs"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
