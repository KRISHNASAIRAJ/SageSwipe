"""F1 Plan: assign expected monthly spend across cards to maximize rewards.

Integer paise everywhere. The model mirrors reward_one() exactly:
  raw_reward = floor(x * bps / 10000)
  category_reward = min(sum(raw_reward), cap_remaining)
  milestone = reward_value * binary(spend_crosses_target)
"""
from __future__ import annotations
from dataclasses import dataclass
from ortools.sat.python import cp_model
from app import metrics
from app.engines.reward import is_excluded


@dataclass
class SpendItem:
    id: str
    category: str
    amount_paise: int
    mcc: str = "0000"
    merchant: str = ""


def solve_plan(
    items: list[SpendItem],
    cards: list[dict],
    rules: list[dict],
    caps: list[dict],
    milestones: list[dict],
    exclusions: list[dict] | None = None,
    spent_reward_paise: dict[str, int] | None = None,
    spent_spend_paise: dict[str, int] | None = None,
    time_limit_seconds: float = 10.0,
) -> dict:
    """Return optimal allocations, expected reward in paise, and solver status."""
    exclusions = exclusions or []
    spent_reward_paise = spent_reward_paise or {}
    spent_spend_paise = spent_spend_paise or {}

    model = cp_model.CpModel()
    n_cards = len(cards)
    card_ids = [c["id"] for c in cards]

    # Rule / cap lookup
    rule_map: dict[tuple[str, str], dict] = {
        (r["card_id"], r["category"]): r for r in rules
    }
    cap_map: dict[tuple[str, str], int] = {
        (c["card_id"], c["category"]): int(c["cap_paise"]) for c in caps
    }

    # 1. DECISION VARIABLES: x[i][j] = paise of item i put on card j
    x: list[list[cp_model.IntVar]] = []
    total_possible = sum(i.amount_paise for i in items)
    for i, item in enumerate(items):
        row = []
        for j, cid in enumerate(card_ids):
            rule = rule_map.get((cid, item.category)) or rule_map.get((cid, "general"))
            var = model.NewIntVar(0, item.amount_paise, f"x_{i}_{j}")
            if rule is None or is_excluded(item.mcc, item.merchant, exclusions):
                model.Add(var == 0)          # cannot put excluded spend on this card
            row.append(var)
        # Every rupee of the item must be assigned to exactly one card
        model.Add(sum(row) == item.amount_paise)
        x.append(row)

    # 2. CAPS: total earned reward per (card, category) is min(raw, cap_remaining)
    reward_terms = []
    cat_keys = {(cid, item.category) for item in items for cid in card_ids}
    for cid, category in cat_keys:
        rule = rule_map.get((cid, category)) or rule_map.get((cid, "general"))
        if rule is None:
            continue
        bps = int(rule["multiplier_bps"])
        raw_terms = []
        for i, item in enumerate(items):
            if item.category != category:
                continue
            j = card_ids.index(cid)
            scaled = model.NewIntVar(0, item.amount_paise * bps, f"scaled_{i}_{j}")
            model.Add(scaled == bps * x[i][j])
            raw = model.NewIntVar(0, item.amount_paise, f"raw_{i}_{j}")
            model.AddDivisionEquality(raw, scaled, 10000)
            raw_terms.append(raw)
        total_raw = sum(raw_terms)
        cap_paise = cap_map.get((cid, category))
        if cap_paise is not None:
            cap_rem = max(0, cap_paise - spent_reward_paise.get(f"{cid}:{category}", 0))
            earned = model.NewIntVar(0, cap_rem, f"earned_{cid}_{category}")
            model.AddMinEquality(earned, [total_raw, cap_rem])
        else:
            earned = model.NewIntVar(0, total_possible * bps // 10000 + 1,
                                     f"earned_{cid}_{category}")
            model.Add(earned == total_raw)
        reward_terms.append(earned)

    # 3. MILESTONES: binary indicator, 1 iff card spend reaches target
    big_m = total_possible + max((int(m["spend_target_paise"]) for m in milestones), default=0) + 1
    for k, m in enumerate(milestones):
        cid = m["card_id"]
        if cid not in card_ids:
            continue
        j = card_ids.index(cid)
        spend = sum(x[i][j] for i in range(len(items))) + spent_spend_paise.get(cid, 0)
        target = int(m["spend_target_paise"])
        hit = model.NewBoolVar(f"ms_hit_{k}")
        model.Add(spend >= target).OnlyEnforceIf(hit)
        model.Add(spend <= target - 1 + big_m * hit)
        reward_terms.append(int(m["reward_value_paise"]) * hit)

    # 4. OBJECTIVE: maximize total reward in paise
    model.Maximize(sum(reward_terms))

    # 5. SOLVE
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_search_workers = 8
    status = solver.Solve(model)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"solver_status": solver.StatusName(status), "allocations": [], "expected_reward_paise": 0}

    allocations = []
    for i, item in enumerate(items):
        for j, cid in enumerate(card_ids):
            amt = solver.Value(x[i][j])
            if amt > 0:
                allocations.append({
                    "item_id": item.id, "category": item.category,
                    "card_id": cid, "allocated_paise": amt,
                })
    reward_paise = int(round(solver.ObjectiveValue()))
    metrics.SOLVER_SECONDS.set(solver.WallTime())
    metrics.PLAN_EXPECTED_REWARD_INR.set(reward_paise / 100)
    return {
        "solver_status": solver.StatusName(status),
        "objective_bound_paise": int(round(solver.BestObjectiveBound())),
        "expected_reward_paise": reward_paise,
        "solve_seconds": solver.WallTime(),
        "allocations": allocations,
    }