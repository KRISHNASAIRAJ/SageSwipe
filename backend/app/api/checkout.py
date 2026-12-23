from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel
from app import metrics
from app.db import get_user_client
from app.deps import user_token
from app.engines.rules import RuleBook
from app.engines.reward import rank_cards
from app.tools.qr import decode_qr_image
from app.tools.mcc import category_from_mcc, is_ambiguous_mcc

router = APIRouter()


class ManualCheckout(BaseModel):
    merchant: str
    category: str = "general"
    amount_rupees: float
    mcc: str = "0000"


@router.post("/checkout/qr")
async def checkout_qr(file: UploadFile = File(...), token: str = Depends(user_token)) -> dict:
    qr = decode_qr_image(await file.read())
    metrics.QR_DECODED.labels(mcc=qr["mcc"]).inc()
    return _rank(qr["pn"] or qr["pa"], category_from_mcc(qr["mcc"]),
                 qr["amount_paise"], qr["mcc"], token,
                 ambiguous=is_ambiguous_mcc(qr["mcc"]))


@router.post("/checkout/manual")
def checkout_manual(req: ManualCheckout, token: str = Depends(user_token)) -> dict:
    return _rank(req.merchant, req.category,
                 int(round(req.amount_rupees * 100)), req.mcc, token, ambiguous=False)


def _rank(merchant, category, amount_paise, mcc, token, ambiguous=False) -> dict:
    book = RuleBook.load(get_user_client(token))
    ranked = rank_cards(
        amount_paise=amount_paise, category=category,
        merchant=merchant, mcc=mcc, **book.to_rank_kwargs()
    )
    return {
        "merchant": merchant, "mcc": mcc, "category": category,
        "amount_paise": amount_paise, "ambiguous_mcc": ambiguous,
        "ranked": ranked[:10],
        "best": ranked[0] if ranked else None,
    }