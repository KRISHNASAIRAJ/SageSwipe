"""Load the user's cards, rules, caps, milestones and exclusions via RLS."""
from dataclasses import dataclass, field


@dataclass
class RuleBook:
    cards: list[dict] = field(default_factory=list)
    rules: list[dict] = field(default_factory=list)
    caps: list[dict] = field(default_factory=list)
    milestones: list[dict] = field(default_factory=list)
    exclusions: list[dict] = field(default_factory=list)
    transactions: list[dict] = field(default_factory=list)

    @classmethod
    def load(cls, supa) -> "RuleBook":
        """Every query is filtered by RLS because `supa` carries the user's JWT."""
        return cls(
            cards=supa.table("cards").select("*").execute().data,
            rules=supa.table("reward_rules").select("*").execute().data,
            caps=supa.table("category_caps").select("*").execute().data,
            milestones=supa.table("milestones").select("*").execute().data,
            exclusions=supa.table("learned_exclusions").select("*").execute().data,
            transactions=supa.table("transactions").select("*").execute().data,
        )

    def to_rank_kwargs(self) -> dict:
        return {
            "cards": self.cards, "rules": self.rules, "caps": self.caps,
            "milestones": self.milestones, "exclusions": self.exclusions,
        }