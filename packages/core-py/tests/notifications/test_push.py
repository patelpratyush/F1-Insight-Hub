import pytest
from f1_core.notifications.push import canonical_push_endpoint


@pytest.mark.parametrize(
    "url",
    [
        "https://fcm.googleapis.com\\@evil.internal/x",
        "https://user@fcm.googleapis.com/x",
        "https://fcm.googleapis.com%2f@evil/x",
        "https://fcm.googleapis%2ecom/x",
        "https://127.0.0.1/x",
        "https://[::1]/x",
        "https://fcm.googleapis.com:8443/x",
        "https://fcm.googleapis.com:abc/x",
        "http://fcm.googleapis.com/x",
        "https://fcm.googleapis.com/x y",
        "https://fcm.googleapis.com/x\n",
        "https://fcm.googleapis.com/\x00",
        "https://evil.com/fcm.googleapis.com",
        "https://fcm.googleapis.com.evil.com/x",
        "https://evilfcm.googleapis.com/x",
        "https:///x",
        "https://fcm.googleapis.com/" + "a" * 2048,
        "javascript:alert(1)",
    ],
)
def test_rejected(url: str) -> None:
    assert canonical_push_endpoint(url) is None


@pytest.mark.parametrize(
    ("url", "canonical"),
    [
        ("https://FCM.googleapis.com/fcm/send/abc", "https://fcm.googleapis.com/fcm/send/abc"),
        (
            "https://fcm.googleapis.com:443/fcm/send/abc#frag",
            "https://fcm.googleapis.com/fcm/send/abc",
        ),
        (
            "https://updates.push.services.mozilla.com/wpush/v2/gAAA",
            "https://updates.push.services.mozilla.com/wpush/v2/gAAA",
        ),
        ("https://web.push.apple.com/QOq", "https://web.push.apple.com/QOq"),
        ("HTTPS://fcm.googleapis.com/x", "https://fcm.googleapis.com/x"),
        (
            "https://wns2-par02p.notify.windows.com/w/?token=AQE",
            "https://wns2-par02p.notify.windows.com/w/?token=AQE",
        ),
        ("https://fcm.googleapis.com", "https://fcm.googleapis.com/"),
    ],
)
def test_accepted_and_canonical(url: str, canonical: str) -> None:
    assert canonical_push_endpoint(url) == canonical
    assert canonical_push_endpoint(canonical) == canonical  # idempotent


def test_extra_hosts_are_exact() -> None:
    assert canonical_push_endpoint("https://push.test.local/x", ("push.test.local",))
    assert canonical_push_endpoint("https://a.push.test.local/x", ("push.test.local",)) is None
