from fastapi import APIRouter, Depends
from pydantic import BaseModel
from app.db import get_user_client
from app.deps import user_token, user_id_from_token
from app.engines.rules import RuleBook
from app.engines.planner import SpendItem, solve_plan

router = APIRouter()


class PlanRequest(BaseModel):
    month: str                      # 'YYYY-MM'
    items: list[dict]               # [{id, category, amount_paise, mcc, merchant}]


@router.post("/plan")
def create_plan(req: PlanRequest, token: str = Depends(user_token)) -> dict:
    supa = get_user_client(token)
    book = RuleBook.load(supa)
    items = [SpendItem(**d) for d in req.items]
    result = solve_plan(items, **book.to_rank_kwargs())

    uid = user_id_from_token(token)
    plan = supa.table("plans").upsert({
        "user_id": uid, "month": req.month,
        "expected_reward_paise": result["expected_reward_paise"],
        "solver_status": result["solver_status"],
    }, on_conflict="user_id,month").execute().data[0]

    if result["allocations"]:
        rows = [{
            "plan_id": plan["id"],
            "item_id": a["item_id"], "category": a["category"],
            "card_id": a["card_id"], "allocated_paise": a["allocated_paise"],
        } for a in result["allocations"]]
        supa.table("plan_allocations").insert(rows).execute()
    return result