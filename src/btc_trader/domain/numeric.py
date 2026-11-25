from decimal import Decimal

MAX_DECIMAL_DIGITS = 28
MAX_DECIMAL_EXPONENT = 30


def is_bounded_decimal(value: Decimal) -> bool:
    parts = value.as_tuple()
    return (
        value.is_finite()
        and len(parts.digits) <= MAX_DECIMAL_DIGITS
        and -MAX_DECIMAL_EXPONENT <= parts.exponent <= MAX_DECIMAL_EXPONENT
        and (not value or abs(value.adjusted()) <= MAX_DECIMAL_EXPONENT)
    )
