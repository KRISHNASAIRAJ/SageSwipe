"""Deterministic reward calculator. NO LLM, NO floats, NO network calls.

Every value is an integer in paise. This file is the source of truth for money
and is covered by golden tests before any other feature uses it.
"""
from __future__ import annotations
from dataclasses import dataclass
from app import metrics


@dataclass(frozen=True)
class RewardResult:
    card_id: str
    base_paise: int
    capped_paise: int
    milestone_paise: int
    penalty_paise: int
    total_paise: int
    capped: bool
    excluded: bool
    reason: str


def cap_remaining(cap_paise: int | None, spent_paise: int) -> int | None:
    """None means no cap applies; otherwise remaining reward budget in paise."""
    if cap_paise is None:
        return None
    return max(0, cap_paise - spent_paise)


def reward_one(
    card_id: str,
    category: str,
    amount_paise: int,
    multiplier_bps: int,
    cap_paise: int | None = None,
    spent_paise: int = 0,
    milestone_paise: int = 0,
    milestone_target_paise: int = 0,
    milestone_spent_paise: int = 0,
    excluded: bool = False,
) -> RewardResult:
    """Compute reward for one transaction on one card, in paise.

    Args:
      multiplier_bps: e.g. 500 = 5%
      cap_paise: max reward paise in the period (None = unlimited)
      spent_paise: reward already earned in this category on this card
      milestone_paise / milestone_target_paise / milestone_spent_paise:
        optional single milestone for this card
      excluded: True if merchant/MCC is in the exclusion list
    """
    if amount_paise <= 0 or multiplier_bps < 0:
        raise ValueError("amount_paise must be > 0 and multiplier_bps >= 0")

    base = (amount_paise * multiplier_bps) // 10000
    rem = cap_remaining(cap_paise, spent_paise)
    was_capped = rem is not None and base > rem
    earned = base if rem is None else min(base, rem)

    # Milestone pays only when THIS transaction crosses the threshold
    ms = 0
    if (
        milestone_paise > 0
        and milestone_target_paise > 0
        and milestone_spent_paise < milestone_target_paise
        and milestone_spent_paise + amount_paise >= milestone_target_paise
    ):
        ms = milestone_paise

    # Exclusion zeroes the reward: earned + ms - penalty == 0
    penalty = (earned + ms) if excluded else 0
    total = earned + ms - penalty
    reason = (
        "excluded merchant/MCC" if excluded else
        "category cap reached" if was_capped and earned + ms == 0 else
        "partially capped" if was_capped else
        "milestone unlocked" if ms > 0 else
        "standard category reward"
    )
    return RewardResult(card_id, base, earned, ms, penalty, total, was_capped, excluded, reason)


def is_excluded(mcc: str, merchant: str, exclusions: list[dict]) -> bool:
    """Match a transaction against learned/documented exclusions."""
    m = mcc.strip()
    name = merchant.lower()
    for ex in exclusions:
        if ex.get("mcc") and str(ex["mcc"]).strip() == m:
            return True
        pat = (ex.get("merchant_pattern") or "").lower().strip()
        if pat and pat in name:
            return True
    return False


def rank_cards(
    cards: list[dict],
    rules: list[dict],
    caps: list[dict],
    milestones: list[dict],
    category: str,
    amount_paise: int,
    mcc: str = "0000",
    merchant: str = "",
    spent_reward_paise: dict[str, int] | None = None,
    spent_spend_paise: dict[str, int] | None = None,
    exclusions: list[dict] | None = None,
) -> list[dict]:
    """Rank all held cards for one purchase. Returns the best card first."""
    spent_reward_paise = spent_reward_paise or {}
    spent_spend_paise = spent_spend_paise or {}
    exclusions = exclusions or []
    by_card_rules = {r["card_id"]: r for r in rules if r["category"] in (category, "general")}
    # Prefer the specific category rule over the generic fallback
    by_card_rules = {
        cid: r for cid, r in by_card_rules.items()
        if r["category"] == category or cid not in {x["card_id"] for x in rules if x["category"] == category}
    }
    by_card_caps = {c["card_id"]: c for c in caps if c["category"] in (category, "general")}
    by_card_ms = {m["card_id"]: m for m in milestones}

    ranked: list[dict] = []
    for card in cards:
        cid = card["id"]
        rule = by_card_rules.get(cid)
        if rule is None:
            continue
        cap = by_card_caps.get(cid)
        ms = by_card_ms.get(cid)
        res = reward_one(
            card_id=cid,
            category=category,
            amount_paise=amount_paise,
            multiplier_bps=int(rule["multiplier_bps"]),
            cap_paise=int(cap["cap_paise"]) if cap else None,
            spent_paise=spent_reward_paise.get(f"{cid}:{category}", 0),
            milestone_paise=int(ms["reward_value_paise"]) if ms else 0,
            milestone_target_paise=int(ms["spend_target_paise"]) if ms else 0,
            milestone_spent_paise=spent_spend_paise.get(cid, 0),
            excluded=is_excluded(mcc, merchant, exclusions),
        )
        ranked.append({
            **card,
            "reward_paise": res.total_paise,
            "base_paise": res.base_paise,
            "capped": res.capped,
            "excluded": res.excluded,
            "reason": res.reason,
            "source_clause": rule.get("source_clause", ""),
        })
    ranked.sort(key=lambda r: (r["reward_paise"], -int(r.get("annual_fee_paise", 0))), reverse=True)
    if ranked:
        metrics.RECOMMENDATION.labels(card=str(ranked[0].get("last4", "unknown"))).inc()
    return ranked