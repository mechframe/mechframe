"""Each of licensing's emails has a name of its own for staff (decision 0128)."""

from licensing.emails import EMAILS

from kernel import email


def test_each_email_is_named_in_the_email_log() -> None:
    labels = {kind: template.label for kind, template in EMAILS.items()}
    assert labels == {
        "licensing.ready": "License ready",
        "licensing.sold_already": "Refund: sold to someone else first",
        "licensing.license_issued": "License sold, for staff",
        "licensing.request_received": "License request, for staff",
    }
    assert all(len(label or "") <= email.MAX_LABEL for label in labels.values())
