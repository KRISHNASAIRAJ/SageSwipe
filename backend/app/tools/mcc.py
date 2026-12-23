"""MCC (ISO 18245) to SageSwipe category mapping.

Keep the map small and explicit. Unknown codes fall back to 'general' rather
than pretending to know - a wrong category produces a wrong reward.
"""
MCC_TO_CATEGORY = {
    "5411": "groceries",      # supermarkets
    "5422": "groceries",      # meat / delicatessens
    "5451": "groceries",      # dairy
    "5541": "fuel",           # service stations
    "5542": "fuel",
    "5983": "fuel",           # fuel dealers
    "5812": "dining",         # restaurants
    "5814": "dining",         # fast food
    "5734": "electronics",    # computer software / electronics
    "5732": "electronics",
    "5311": "shopping",       # department stores
    "5310": "shopping",
    "5942": "shopping",       # book stores
    "5977": "shopping",       # cosmetics
    "4121": "travel",         # taxis / ride-hailing
    "3000": "travel",         # airlines
    "3501": "travel",         # hotels
    "7011": "travel",
    "6012": "general",        # financial institutions (NOT a real merchant cat)
    "6051": "general",        # UPI / wallets (NOT a real merchant cat)
    "0000": "general",
}


def category_from_mcc(mcc: str) -> str:
    return MCC_TO_CATEGORY.get(str(mcc).strip(), "general")


def is_ambiguous_mcc(mcc: str) -> bool:
    """MCCs that describe the payment rail, not the merchant."""
    return str(mcc).strip() in {"6012", "6051", "0000", ""}