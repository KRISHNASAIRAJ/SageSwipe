"""LangGraph supervisor: routes intent, delegates to deterministic tools.

Concept: the supervisor owns CONTROL FLOW, not arithmetic.
Each branch is a node; conditional_edges choose the branch from state["intent"].
"""
from __future__ import annotations
from typing import TypedDict
from langgraph.graph import StateGraph, END
from app import metrics
from app.rag.pinecone_store import Hit, hybrid_search
from app.rag.rerank import rerank
from app.llm.groq_client import cited_answer


class State(TypedDict, total=False):
    question: str
    intent: str
    hits: list[Hit]
    answer: str
    clause_ids: list[str]
    ranked_cards: list[dict]
    reason: str
    amount_paise: int
    merchant: str
    mcc: str


def detect_intent(question: str) -> str:
    """Fast deterministic routing. In Phase 3+ the QR endpoint calls checkout directly."""
    q = question.lower()
    if any(k in q for k in ("which card", "best card", "use my", "checkout", "qr")):
        return "decide"
    return "ask_tnc"


def retrieve(state: State) -> State:
    with metrics.RETRIEVAL_LATENCY.time():
        hits = hybrid_search(state["question"], top_k=50)
    return {"hits": hits}


def rerank_node(state: State) -> State:
    return {"hits": rerank(state["question"], state["hits"], top_n=8)}


def route(state: State) -> State:
    return {"intent": detect_intent(state["question"])}


def answer_tnc(state: State) -> State:
    out = cited_answer(state["question"], state["hits"])
    return {"answer": out.answer, "clause_ids": out.clause_ids}


def decide(state: State) -> State:
    """Checkout branch: rank cards via the deterministic reward engine."""
    from app.engines.reward import rank_cards
    from app.db import get_user_client
    # Called from an authenticated endpoint via graph.invoke(..., config=...)
    # For readability the API passes pre-loaded cards in state via a helper.
    ranked = state.get("ranked_cards") or rank_cards(
        state.get("cards", []), state.get("rules", []),
        state.get("caps", []), state.get("milestones", []),
        state.get("category", "general"), state.get("amount_paise", 0),
    )
    top = ranked[0] if ranked else {}
    return {
        "ranked_cards": ranked,
        "reason": f"Best: {top.get('issuer','')} ••••{top.get('last4','')} — "
                  f"₹{top.get('reward_paise',0)/100:.2f} expected reward",
    }


def build_graph():
    g = StateGraph(State)
    g.add_node("retrieve", retrieve)
    g.add_node("rerank", rerank_node)
    g.add_node("route", route)
    g.add_node("answer_tnc", answer_tnc)
    g.add_node("decide", decide)
    g.set_entry_point("retrieve")
    g.add_edge("retrieve", "rerank")
    g.add_edge("rerank", "route")
    g.add_conditional_edges(
        "route",
        lambda s: s["intent"],
        {"ask_tnc": "answer_tnc", "decide": "decide"},
    )
    g.add_edge("answer_tnc", END)
    g.add_edge("decide", END)
    return g.compile()


app_graph = build_graph()