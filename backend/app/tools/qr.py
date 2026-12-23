"""Decode a UPI QR image and parse the URI."""
from __future__ import annotations
from urllib.parse import urlparse, parse_qs
import numpy as np
import cv2
import zxingcpp


def parse_upi_uri(uri: str) -> dict:
    """upi://pay?pa=x@y&pn=Name&mc=5411&am=2450 → dict"""
    u = urlparse(uri.strip())
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    return {
        "pa": q.get("pa", ""),
        "pn": q.get("pn", ""),
        "mcc": q.get("mc", "0000"),
        "amount_paise": int(round(float(q.get("am", "0")) * 100)),
        "currency": q.get("cu", "INR"),
        "raw": uri,
    }


def decode_qr_image(image_bytes: bytes) -> dict:
    """Try zxing-cpp first, OpenCV as fallback; raise if neither reads a QR."""
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not decode image bytes")

    results = zxingcpp.read_barcodes(img)
    text = results[0].text if results else None
    if not text:
        text, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
    if not text:
        raise ValueError("No QR code found in image")
    if not text.lower().startswith("upi:"):
        raise ValueError("QR is not a UPI payment URI")
    return parse_upi_uri(text)