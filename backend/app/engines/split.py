"""F2 Split: optimally split ONE purchase across 2+ cards."""
from __future__ import annotations
from ortools.sat.python import cp_model
from app import metrics
from app.engines.reward import is_excluded


def solve_split(
    amount_paise: int,
    category: str,
    cards: list[dict],
    rules: list[dict],
    caps: list[dict],
    milestones: list[dict] | None = None,
    exclusions: list[dict] | None = None,
    mcc: str = "0000",
    merchant: str = "",
    min_slice_paise: int = 100_000,     # ₹1,000 default
    spent_reward_paise: dict[str, int] | None = None,
) -> dict:
    exclusions = exclusions or []
    spent_reward_paise = spent_reward_paise or {}
    model = cp_model.CpModel()
    card_ids = [c["id"] for c in cards]
    rule_map = {(r["card_id"], r["category"]): r for r in rules}
    cap_map = {(c["card_id"], c["category"]): int(c["cap_paise"]) for c in caps}

    x, use, pay_terms = [], [], []
    for j, cid in enumerate(card_ids):
        rule = rule_map.get((cid, category)) or rule_map.get((cid, "general"))
        v = model.NewIntVar(0, amount_paise, f"x_{j}")
        u = model.NewBoolVar(f"use_{j}")
        model.Add(v >= min_slice_paise).OnlyEnforceIf(u)
        model.Add(v == 0).OnlyEnforceIf(u.Not())
        if rule is None or is_excluded(mcc, merchant, exclusions):
            model.Add(u == 0)
        x.append(v)
        use.append(u)
        if rule is not None:
            bps = int(rule["multiplier_bps"])
            scaled = model.NewIntVar(0, amount_paise * bps, f"scaled_{j}")
            model.Add(scaled == bps * v)
            raw = model.NewIntVar(0, amount_paise, f"raw_{j}")
            model.AddDivisionEquality(raw, scaled, 10000)
            cap = cap_map.get((cid, category))
            if cap is not None:
                rem = max(0, cap - spent_reward_paise.get(f"{cid}:{category}", 0))
                pay = model.NewIntVar(0, rem, f"pay_{j}")
                model.AddMinEquality(pay, [raw, rem])
            else:
                pay = raw
            pay_terms.append(pay)

    model.Add(sum(x) == amount_paise)
    model.Add(sum(use) >= 2)             # F2 requires an actual split
    model.Maximize(sum(pay_terms))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5.0
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"solver_status": solver.StatusName(status), "slices": [], "split_reward_paise": 0}

    slices = [
        {"card_id": cid, "amount_paise": solver.Value(x[j])}
        for j, cid in enumerate(card_ids) if solver.Value(x[j]) > 0
    ]
    split_reward = int(round(solver.ObjectiveValue()))

    # Best single-card baseline for the honest gain comparison
    best_single = 0
    for cid in card_ids:
        rule = rule_map.get((cid, category)) or rule_map.get((cid, "general"))
        if rule is None or is_excluded(mcc, merchant, exclusions):
            continue
        cap = cap_map.get((cid, category))
        rem = None if cap is None else max(0, cap - spent_reward_paise.get(f"{cid}:{category}", 0))
        base = (amount_paise * int(rule["multiplier_bps"])) // 10000
        best_single = max(best_single, base if rem is None else min(base, rem))
    gain = split_reward - best_single
    metrics.SPLIT_GAIN_INR.set(gain / 100)
    return {
        "solver_status": solver.StatusName(status),
        "slices": slices,
        "split_reward_paise": split_reward,
        "best_single_card_paise": best_single,
        "gain_paise": gain,
        "recommend_split": gain > 0,
        "explanation": (
            f"Splitting across {len(slices)} cards earns ₹{split_reward/100:.2f}, "
            f"₹{gain/100:.2f} more than the best single card."
            if gain > 0 else "No reward gain from splitting — use one card."
        ),
    }