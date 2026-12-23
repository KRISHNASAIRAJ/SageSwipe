"""F3 Prove: replay history under actual vs greedy vs planned, with 95% CI.

Seeded and reproducible (BOOTSTRAP_SEED = 42) as required by the eval section.
"""
from __future__ import annotations
import random
from app import metrics
from app.engines.reward import reward_one
from app.engines.planner import SpendItem, solve_plan

BOOTSTRAP_SEED = 42
BOOTSTRAP_B = 1000


def _reward_on(
    card_id: str, category: str, amount_paise: int, mcc: str, merchant: str,
    book, reward_spent: dict, spend_done: dict, exclusions: list[dict],
) -> int:
    rule = next((r for r in book.rules if r["card_id"] == card_id and r["category"] == category), None)
    rule = rule or next((r for r in book.rules if r["card_id"] == card_id and r["category"] == "general"), None)
    if rule is None:
        return 0
    cap = next((c for c in book.caps if c["card_id"] == card_id and c["category"] == category), None)
    ms = next((m for m in book.milestones if m["card_id"] == card_id), None)
    res = reward_one(
        card_id, category, amount_paise, int(rule["multiplier_bps"]),
        cap_paise=int(cap["cap_paise"]) if cap else None,
        spent_paise=reward_spent.get((card_id, category), 0),
        milestone_paise=int(ms["reward_value_paise"]) if ms else 0,
        milestone_target_paise=int(ms["spend_target_paise"]) if ms else 0,
        milestone_spent_paise=spend_done.get(card_id, 0),
        excluded=is_excluded_safe(mcc, merchant, exclusions),
    )
    reward_spent[(card_id, category)] = reward_spent.get((card_id, category), 0) + res.capped_paise
    spend_done[card_id] = spend_done.get(card_id, 0) + amount_paise
    return res.total_paise


def is_excluded_safe(mcc: str, merchant: str, exclusions: list[dict]) -> bool:
    from app.engines.reward import is_excluded
    return is_excluded(mcc, merchant, exclusions)


def bootstrap_ci(deltas: list[int], b: int = BOOTSTRAP_B, seed: int = BOOTSTRAP_SEED) -> dict:
    """Percentile bootstrap CI for the TOTAL gain in paise (same scale as headline)."""
    if not deltas:
        return {"total_paise": 0, "lo_paise": 0, "hi_paise": 0}
    rng = random.Random(seed)
    n = len(deltas)
    totals = []
    for _ in range(b):
        sample = [deltas[rng.randrange(n)] for _ in range(n)]
        totals.append(sum(sample))
    totals.sort()
    return {
        "total_paise": int(sum(deltas)),
        "lo_paise": int(totals[int(0.025 * b)]),
        "hi_paise": int(totals[int(0.975 * b)]),
    }


def prove_month(transactions: list[dict], book) -> dict:
    """Compare actual, greedy and planned over one month of transactions."""
    if not transactions:
        return {"error": "No transactions to replay"}
    card_ids = {c["id"] for c in book.cards}
    items = [SpendItem(t["id"], t["category"], int(t["amount_paise"]),
                       t.get("mcc", "0000"), t.get("merchant", "")) for t in transactions]

    # (c) PLANNED: CP-SAT chooses one card per transaction
    plan = solve_plan(items, **book.to_rank_kwargs())
    planned_card = {a["item_id"]: a["card_id"] for a in plan["allocations"]}

    spent_actual_r, spent_actual_s = {}, {}
    spent_greedy_r, spent_greedy_s = {}, {}
    spent_plan_r, spent_plan_s = {}, {}
    rows, deltas = [], []

    for t in transactions:
        tid = t["id"]
        cat, amt = t["category"], int(t["amount_paise"])
        mcc, merch = t.get("mcc", "0000"), t.get("merchant", "")
        actual_id = t["card_id"]
        greedy_id, greedy_best = None, -1
        for cid in card_ids:
            r = reward_one(
                cid, cat, amt,
                int(next((x["multiplier_bps"] for x in book.rules
                          if x["card_id"] == cid and x["category"] == cat), 0)),
                spent_paise=spent_greedy_r.get((cid, cat), 0),
                excluded=is_excluded_safe(mcc, merch, book.exclusions),
            ).total_paise
            if r > greedy_best:
                greedy_id, greedy_best = cid, r
        plan_id = planned_card.get(tid, actual_id)

        a = _reward_on(actual_id, cat, amt, mcc, merch, book, spent_actual_r, spent_actual_s, book.exclusions)
        g = _reward_on(greedy_id or actual_id, cat, amt, mcc, merch, book, spent_greedy_r, spent_greedy_s, book.exclusions)
        p = _reward_on(plan_id, cat, amt, mcc, merch, book, spent_plan_r, spent_plan_s, book.exclusions)
        delta = p - a
        deltas.append(delta)
        rows.append({"tx_id": tid, "merchant": merch, "actual_paise": a,
                     "greedy_paise": g, "planned_paise": p, "delta_paise": delta})

    totals = {
        "actual_paise": sum(r["actual_paise"] for r in rows),
        "greedy_paise": sum(r["greedy_paise"] for r in rows),
        "planned_paise": sum(r["planned_paise"] for r in rows),
    }
    totals["missed_vs_actual_paise"] = totals["planned_paise"] - totals["actual_paise"]
    totals["gain_vs_greedy_paise"] = totals["planned_paise"] - totals["greedy_paise"]
    ci = bootstrap_ci([r["delta_paise"] for r in rows])
    metrics.COUNTERFACTUAL_GAIN_INR.set(totals["missed_vs_actual_paise"] / 100)
    return {
        "solver_status": plan["solver_status"],
        "totals": totals,
        "bootstrap_ci": ci,
        "rows": rows,
        "headline": f"You missed ₹{totals['missed_vs_actual_paise']/100:.2f} on these transactions",
    }