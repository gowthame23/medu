import json
from unittest.mock import patch

import pytest

from app.core.config import Settings, settings
from app.providers.notify import BrevoEmailSender, get_email_sender


@pytest.mark.asyncio
async def test_brevo_sends_expected_request(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "brevo")
    monkeypatch.setattr(settings, "EMAIL_API_KEY", "fake-key")
    monkeypatch.setattr(settings, "EMAIL_FROM", "sender@example.com")
    sender = get_email_sender()
    assert isinstance(sender, BrevoEmailSender)

    with patch("app.providers.notify.urllib.request.urlopen") as urlopen:
        await sender.send_email("to@example.com", "Code", "123456")

    request = urlopen.call_args.args[0]
    assert request.get_header("Api-key") == "fake-key"
    assert json.loads(request.data)["to"] == [{"email": "to@example.com"}]


def test_brevo_without_key_is_refused():
    with pytest.raises(ValueError):
        Settings(EMAIL_PROVIDER="brevo", EMAIL_API_KEY="", EMAIL_FROM="")
