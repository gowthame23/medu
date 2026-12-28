from pydantic import Field
from app.schemas.common import StrictBaseModel


class VerificationSendResponse(StrictBaseModel):
    status: str = "accepted"
    message: str = "Verification code dispatched if eligible."


class VerificationConfirmRequest(StrictBaseModel):
    code: str = Field(..., min_length=1, max_length=20, description="Verification code")


class VerificationConfirmResponse(StrictBaseModel):
    status: str = "confirmed"
    channel: str

