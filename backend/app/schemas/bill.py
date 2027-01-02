import uuid
from datetime import date, datetime
from typing import Optional, Annotated, Any
from enum import Enum
from urllib.parse import urlparse
from pydantic import Field, BeforeValidator, field_validator

from app.schemas.common import StrictBaseModel, Money, PositiveMoney


def validate_https_website_url(v: Any) -> Optional[str]:
    """Allow only blank/None or valid https:// URLs with a hostname and no credentials."""
    if v is None:
        return None
    if not isinstance(v, str):
        raise ValueError("Website link must be text.")
    s = v.strip()
    if not s:
        return None
    if len(s) > 500:
        raise ValueError("Website link must be 500 characters or fewer.")
    if any(ch.isspace() or ord(ch) < 32 for ch in s):
        raise ValueError("Website link cannot contain spaces or control characters.")
    if not s.lower().startswith("https://"):
        raise ValueError("Website link must start with https://.")
    normalized = "https://" + s[8:]
    parsed = urlparse(normalized)
    if parsed.scheme != "https":
        raise ValueError("Website link must start with https://.")
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise ValueError("Website link cannot include a username or password.")
    host = parsed.hostname
    if (
        not host
        or "." not in host
        or host.startswith(".")
        or host.endswith(".")
        or ".." in host
        or any(not label for label in host.split("."))
    ):
        raise ValueError("Website link must include a website name (for example, netflix.com).")
    return normalized


HttpsWebsiteUrl = Annotated[str, BeforeValidator(validate_https_website_url)]


class BillCategory(str, Enum):
    UTILITY = "utility"
    HOUSING = "housing"
    TELECOM = "telecom"
    SUBSCRIPTION = "subscription"
    OTHER = "other"


class RecurrenceInterval(str, Enum):
    NONE = "NONE"
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"
    QUARTERLY = "QUARTERLY"
    YEARLY = "YEARLY"


class UpcomingRadarCreateRequest(StrictBaseModel):
    title: str = Field(min_length=1, max_length=100)
    amount: PositiveMoney
    due_date: date
    consumer_number: Optional[str] = Field(None, max_length=100)
    website_url: Optional[HttpsWebsiteUrl] = None
    amount_varies: bool = False
    category: Optional[BillCategory] = BillCategory.UTILITY
    recurrence_interval: Optional[RecurrenceInterval] = RecurrenceInterval.NONE


class UpcomingRadarUpdateRequest(StrictBaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=100)
    amount: Optional[PositiveMoney] = None
    due_date: Optional[date] = None
    consumer_number: Optional[str] = Field(None, max_length=100)
    website_url: Optional[HttpsWebsiteUrl] = None
    amount_varies: Optional[bool] = None
    category: Optional[BillCategory] = None
    recurrence_interval: Optional[RecurrenceInterval] = None


class UpcomingRadarResponse(StrictBaseModel):
    id: uuid.UUID
    user_id: Optional[uuid.UUID]
    family_group_id: Optional[uuid.UUID]
    created_by_user_id: Optional[uuid.UUID]
    title: str
    amount: Money
    due_date: date
    consumer_number_masked: Optional[str] = None
    website_url: Optional[str] = None
    amount_varies: bool = False
    category: str
    bill_status: str  # UNPAID, PAID, OVERDUE
    recurrence_interval: str
    is_paid: bool
    paid_time: Optional[str] = None
    paid_at: Optional[datetime]
    created_at: datetime

    # Attributions
    paid_by_user_id: Optional[uuid.UUID] = None
    paid_by_display_name: Optional[str] = None
    payment_reference: Optional[str] = None
    proof_reference: Optional[str] = None
    has_proof: bool = False


class UpcomingRadarDetailResponse(UpcomingRadarResponse):
    consumer_number_full: Optional[str] = None


class MarkPaidCovers(str, Enum):
    ONCE = "ONCE"
    MONTHLY = "MONTHLY"
    QUARTERLY = "QUARTERLY"
    YEARLY = "YEARLY"


class MarkPaidRequest(StrictBaseModel):
    amount: Optional[PositiveMoney] = None
    covers: Optional[MarkPaidCovers] = None
    next_due_date: Optional[date] = None
    # When it was actually paid, if known; otherwise "now" is recorded.
    paid_on: Optional[date] = None
    paid_time: Optional[str] = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    proof_reference: Optional[str] = Field(None, max_length=100)

    @field_validator("proof_reference")
    @classmethod
    def clean_proof_reference(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class FamilyMarkPaidRequest(MarkPaidRequest):
    # Shared Family login uses this to name the member who paid.
    paid_by_user_id: Optional[uuid.UUID] = None


class MockBBPSFetchRequest(StrictBaseModel):
    biller_id: str = Field(min_length=1, max_length=50)
    consumer_number: str = Field(min_length=1, max_length=100)


class FetchedBillResponse(StrictBaseModel):
    biller_name: str
    consumer_number: str
    amount: Money
    due_date: date
    category: str


class BillProofMetadataResponse(StrictBaseModel):
    id: uuid.UUID
    bill_id: uuid.UUID
    content_type: str
    file_size: int
    created_at: datetime
