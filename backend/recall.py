from fastapi import APIRouter, HTTPException, Request
from backend.auth import current_user
from agent.user_memory import account_memory
from retrieval.llm import LLMResponseError, LLMUnavailable
from retrieval.service import RecallRequest, get_engine

router = APIRouter(tags=["基础召回"])

@router.post("/recall")
def recall(request: RecallRequest, http: Request):
    try:
        user_id = current_user(http)['id']
        profile = account_memory(user_id)
        interval = profile['preferred_price']
        user = dict(preferred_categories=profile['recent_categories'], preferred_brands=[],
                    budget_target=sum(interval) / 2 if interval else 0)
        return get_engine().recall(request.model_copy(update={'user_id': user_id}), user_override=user)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown user_id") from exc
    except LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LLMResponseError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail="Missing retrieval artifacts. Run python -m tools.prepare_retrieval.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Retrieval artifacts invalid or stale. Rerun python -m tools.prepare_retrieval.") from exc

@router.get("/recall/status")
def recall_status():
    """Local readiness only; never calls the provider or returns credentials."""
    try:
        engine = get_engine()
        return {"local_ready": True, "product_count": len(engine.products),
                "user_count": len(engine.users), "llm": engine.llm.configuration_status()}
    except (OSError, ValueError):
        raise HTTPException(status_code=503, detail="Local retrieval artifacts missing or stale.")
