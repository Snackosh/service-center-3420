from decimal import Decimal, ROUND_HALF_UP
K = 3420
DISCOUNT_PERCENT = K % 15
DISCOUNT_THRESHOLD = Decimal(K * 100)
FILTER_MIN = Decimal(K * 50)
FILTER_MAX = Decimal(K * 150)
REPORT_PERIOD_DAYS = K
SEED_RECORDS = K * 10

def calculate_discount(total: Decimal | int | float) -> dict:
    amount = Decimal(str(total)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    eligible = amount > DISCOUNT_THRESHOLD
    percent = DISCOUNT_PERCENT if eligible else 0
    discount = (amount * Decimal(percent) / Decimal("100")).quantize(Decimal("0.01"))
    return {"eligible": eligible, "discount_percent": percent, "discount_amount": discount, "final_amount": amount - discount}

def can_edit_request(role: str, owner_id: int, current_user_id: int) -> bool:
    return role == "admin" or (role == "user" and owner_id == current_user_id and K % 2 == 0)
