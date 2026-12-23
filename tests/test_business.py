from decimal import Decimal

import pytest

from backend.app.business import (
    DISCOUNT_PERCENT,
    DISCOUNT_THRESHOLD,
    FILTER_MAX,
    FILTER_MIN,
    K,
    REPORT_PERIOD_DAYS,
    SEED_RECORDS,
    calculate_discount,
    can_edit_request,
)


def test_variant_k_is_3420():
    assert K == 3420


def test_discount_percent_is_zero_for_variant():
    assert DISCOUNT_PERCENT == 0


def test_discount_threshold_is_342000():
    assert DISCOUNT_THRESHOLD == Decimal("342000")


def test_filter_min_is_171000():
    assert FILTER_MIN == Decimal("171000")


def test_filter_max_is_513000():
    assert FILTER_MAX == Decimal("513000")


def test_report_period_is_3420_days():
    assert REPORT_PERIOD_DAYS == 3420


def test_seed_count_is_34200():
    assert SEED_RECORDS == 34200


def test_discount_not_eligible_below_threshold():
    result = calculate_discount(Decimal("342000"))
    assert result["eligible"] is False


def test_discount_not_eligible_at_threshold():
    result = calculate_discount(Decimal("342000.00"))
    assert result["eligible"] is False


def test_discount_eligible_above_threshold():
    result = calculate_discount(Decimal("342000.01"))
    assert result["eligible"] is True


def test_discount_amount_is_zero_for_even_variant():
    result = calculate_discount(Decimal("500000"))
    assert result["discount_amount"] == Decimal("0.00")


def test_final_amount_equals_total_for_zero_discount():
    result = calculate_discount(Decimal("500000"))
    assert result["final_amount"] == Decimal("500000.00")


def test_total_is_rounded_to_two_decimal_places():
    result = calculate_discount(Decimal("100.126"))
    assert result["final_amount"] == Decimal("100.13")


def test_admin_can_edit_any_request():
    assert can_edit_request("admin", owner_id=10, current_user_id=99) is True


def test_user_can_edit_own_request():
    assert can_edit_request("user", owner_id=10, current_user_id=10) is True


def test_user_cannot_edit_other_users_request():
    assert can_edit_request("user", owner_id=10, current_user_id=11) is False


def test_unknown_role_cannot_edit_request():
    assert can_edit_request("guest", owner_id=10, current_user_id=10) is False


@pytest.mark.parametrize("amount,expected", [(0, Decimal("0.00")), (1, Decimal("1.00")), (171000, Decimal("171000.00")), (513000, Decimal("513000.00"))])
def test_discount_calculation_keeps_amount_for_zero_percent(amount, expected):
    assert calculate_discount(amount)["final_amount"] == expected
