"""Pydantic schemas: the contract between extraction, engines, API and UI.

Everything money-related is an int in paise. No floats anywhere in this file.
"""
from datetime import date
from pydantic import BaseModel, Field


class Card(BaseModel):
    id: str
    issuer: str
    network: str = "Rupay"
    last4: str = "0000"
    annual_fee_paise: int = 0
    fee_waiver_paise: int = 0


class Cap(BaseModel):
    card_id: str
    category: str
    cap_paise: int
    period: str = "monthly"
    scope: str = "category"          # 'category' | 'card_total'


class RewardRule(BaseModel):
    card_id: str
    category: str
    multiplier_bps: int = Field(ge=0)   # 500 == 5%
    cap_paise: int | None = None
    exclusion_notes: str = ""
    confidence: float = 0.9
    source_clause: str = ""


class Milestone(BaseModel):
    card_id: str
    spend_target_paise: int = Field(gt=0)
    reward_value_paise: int = Field(ge=0)
    period: str = "monthly"


class Transaction(BaseModel):
    id: str
    card_id: str
    merchant: str
    mcc: str = "0000"
    category: str = "general"
    amount_paise: int = Field(gt=0)
    tx_date: date | None = None
    review_required: bool = False


class ExtractedTx(BaseModel):
    """One row produced by the LLM from a statement PDF."""
    merchant: str
    mcc: str = "0000"
    amount_paise: int = Field(gt=0)
    tx_date: str
    confidence: float = Field(ge=0, le=1)
    raw_line: str = ""


class StatementExtraction(BaseModel):
    """Strict schema for Groq structured output on a statement."""
    transactions: list[ExtractedTx] = Field(default_factory=list)
    period: str = ""


class ExtractedRule(BaseModel):
    """One reward rule extracted from a T&C clause."""
    category: str
    multiplier_bps: int = Field(ge=0)
    cap_paise: int | None = None
    exclusion_notes: str = ""
    confidence: float = Field(ge=0, le=1)
    source_clause: str


class CitedAnswer(BaseModel):
    """Citation contract: answer + the clause IDs actually used."""
    answer: str
    clause_ids: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    grounded: bool = False