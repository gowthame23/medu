from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Annotated
from pydantic import (
    BaseModel,
    BeforeValidator,
    PlainSerializer,
    ConfigDict,
    field_validator,
)

# Money columns are NUMERIC(14, 2): at most 12 digits before the decimal point.
MAX_MONEY_INTEGER_DIGITS = 12


def validate_money(v: Any) -> Decimal:
    """
    Validates monetary values:
    - Never accepts float
    - Accepts str, int, Decimal
    - Rejects more than 2 decimal places
    """
    if isinstance(v, float):
        raise ValueError(
            "Floats are strictly forbidden for financial calculations. Use string or Decimal."
        )
    if isinstance(v, (str, int, Decimal)):
        try:
            d = Decimal(str(v))
        except Exception:
            raise ValueError(f"Invalid monetary decimal format: {v}")
        # 'NaN' and 'Infinity' parse as Decimals but are not amounts of money.
        if not d.is_finite():
            raise ValueError("Amount must be a real number.")
        # Larger values would not fit the database column (it would fail with
        # an error instead of a clear message).
        if d != 0 and d.adjusted() >= MAX_MONEY_INTEGER_DIGITS:
            raise ValueError("Amount is too large.")
        # Check decimal places
        sign, digits, exponent = d.as_tuple()
        if exponent < -2:
            raise ValueError(
                f"Monetary values cannot have more than 2 decimal places: {v}"
            )
        return d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    raise ValueError(f"Unsupported money type: {type(v)}")


def serialize_money(v: Decimal) -> str:
    """Serializes Decimal as fixed 2-decimal string e.g. '1499.00'."""
    return f"{v:.2f}"


Money = Annotated[
    Decimal,
    BeforeValidator(validate_money),
    PlainSerializer(serialize_money, return_type=str, when_used="json-unless-none"),
]


def validate_positive_money(v: Any) -> Decimal:
    d = validate_money(v)
    if d <= 0:
        raise ValueError("Amount must be greater than zero.")
    return d


# For amounts a person types in (a bill's amount). Money alone also covers
# computed figures, where zero is normal.
PositiveMoney = Annotated[
    Decimal,
    BeforeValidator(validate_positive_money),
    PlainSerializer(serialize_money, return_type=str, when_used="json-unless-none"),
]


class StrictBaseModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        from_attributes=True,
    )

    @field_validator("*", mode="before")
    @classmethod
    def _no_null_character(cls, v: Any) -> Any:
        # PostgreSQL text cannot hold the NUL character; refuse it up front
        # with a clear message instead of failing inside the database.
        if isinstance(v, str) and "\x00" in v:
            raise ValueError("Text cannot contain the null character.")
        return v
