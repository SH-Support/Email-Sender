import pytest
from app.database.models import Recipient
from app.services.consent import record_consent


def test_record_consent_captures_source_and_timestamp() -> None:
    recipient = Recipient(
        email="person@example.com",
        unsubscribe_token="secure-token",
        consented=False,
        unsubscribed=True,
    )
    record_consent(recipient, source="Website signup form")
    assert recipient.consented is True
    assert recipient.unsubscribed is False
    assert recipient.consent_source == "Website signup form"
    assert recipient.consented_at is not None


def test_record_consent_rejects_empty_source() -> None:
    recipient = Recipient(
        email="person@example.com",
        unsubscribe_token="secure-token",
        consented=False,
        unsubscribed=False,
    )
    with pytest.raises(ValueError):
        record_consent(recipient, source="  ")
