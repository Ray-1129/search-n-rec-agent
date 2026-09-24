from fastapi import APIRouter
from agent.query_understanding import QueryRequest, QueryResult, understand_query

router = APIRouter(prefix="/query", tags=["需求理解"])

@router.post("/understand", response_model=QueryResult)
def understand(request: QueryRequest) -> QueryResult:
    return understand_query(request.query)
