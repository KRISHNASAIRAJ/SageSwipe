"""Central Prometheus registry.

Concept: metrics are not logs. A counter only goes up (requests, errors);
a gauge goes up or down (last retrieval latency, last expected reward).
Grafana scrapes /metrics every 15 seconds and plots these over time.
"""
from prometheus_client import Counter, Gauge, Histogram

DOCUMENTS_INGESTED = Counter(
    "sageswipe_documents_ingested_total", "Documents ingested", ["type"]
)
PDF_PARSE_FAILURES = Counter(
    "sageswipe_pdf_parse_failures_total", "PDF parse failures"
)
EXTRACTION_CONFIDENCE = Gauge(
    "sageswipe_extraction_confidence", "Last extraction confidence"
)
RETRIEVAL_LATENCY = Histogram(
    "sageswipe_retrieval_latency_seconds", "Hybrid retrieval latency"
)
RERANK_TOP1_SCORE = Gauge(
    "sageswipe_rerank_top1_score", "Top rerank relevance score"
)
CITATION_INVALID = Counter(
    "sageswipe_citation_invalid_total", "Answers dropped for invalid citations"
)
QR_DECODED = Counter("sageswipe_qr_decoded_total", "QR codes decoded", ["mcc"])
RECOMMENDATION = Counter(
    "sageswipe_recommendation_total", "Checkout recommendations", ["card"]
)
SOLVER_SECONDS = Gauge("sageswipe_solver_seconds", "Last CP-SAT solve time")
PLAN_EXPECTED_REWARD_INR = Gauge(
    "sageswipe_plan_expected_reward_inr", "Last plan expected reward in INR"
)
SPLIT_GAIN_INR = Gauge("sageswipe_split_gain_inr", "Last split gain over F1")
COUNTERFACTUAL_GAIN_INR = Gauge(
    "sageswipe_counterfactual_gain_inr", "Last counterfactual gain"
)