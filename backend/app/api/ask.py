from fastapi import APIRouter, Depends
from pydantic import BaseModel
from app.deps import user_token
from app.agents.graphs import app_graph

from pydantic import BaseModel
from app.agents.graphs import app_graph

router = APIRouter()


class AskRequest(BaseModel):
    question: str


@router.post("/ask")
def ask(req: AskRequest, token: str = Depends(user_token)) -> dict:
    """Cited Q&A over the user's card T&Cs."""
    state = app_graph.invoke({"question": req.question})
    return {
        "answer": state.get("answer", ""),
        "clause_ids": state.get("clause_ids", []),
        "grounded": bool(state.get("clause_ids")),
    }
