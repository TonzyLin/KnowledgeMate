from fastapi import APIRouter

from app.api.auth import router as auth_router
from app.api.documents import router as documents_router
from app.api.chat import router as chat_router
from app.api.conversations import router as conversations_router
from app.api.tasks import router as tasks_router
from app.api.retrieval import router as retrieval_router
from app.api.evaluation import router as evaluation_router
from app.api.evaluation_runs import router as evaluation_runs_router
from app.api.agent import router as agent_router


api_router = APIRouter()

api_router.include_router(auth_router)
api_router.include_router(documents_router)
api_router.include_router(chat_router)
api_router.include_router(conversations_router)
api_router.include_router(tasks_router)
api_router.include_router(retrieval_router)
api_router.include_router(evaluation_router)
api_router.include_router(evaluation_runs_router)
api_router.include_router(agent_router)


@api_router.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "ok",
        "service": "KnowledgeMate API",
    }