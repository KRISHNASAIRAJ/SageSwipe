from fastapi import APIRouter, Depends
from pydantic import BaseModel
from app.db import get_user_client
from app.deps import user_token
from app.engines.rules import RuleBook
from app.engines.split import solve_split
from app.engines.prove import prove_month

router = APIRouter()


class SplitRequest(BaseModel):
    amount_rupees: float
    category: str = "general"
    mcc: str = "0000"
    merchant: str = ""
    min_slice_rupees: float = 1000


class ProveRequest(BaseModel):
    month: str


@router.post("/split")
def split_purchase(req: SplitRequest, token: str = Depends(user_token)) -> dict:
    book = RuleBook.load(get_user_client(token))
    return solve_split(
        amount_paise=int(round(req.amount_rupees * 100)),
        category=req.category, mcc=req.mcc, merchant=req.merchant,
        min_slice_paise=int(round(req.min_slice_rupees * 100)),
        **book.to_rank_kwargs(),
    )


@router.post("/prove")
def prove(req: ProveRequest, token: str = Depends(user_token)) -> dict:
    supa = get_user_client(token)
    book = RuleBook.load(supa)
    rows = supa.table("transactions").select("*").order("tx_date").execute().data
    if req.month != "all":
        rows = [r for r in rows if str(r.get("tx_date", "")).startswith(req.month)]
    return prove_month(rows, book)