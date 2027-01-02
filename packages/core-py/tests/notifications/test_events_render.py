import pytest
from f1_core.notifications.events import (
    EVENT_TYPES,
    Audience,
    EventType,
    NotificationEvent,
    event_id,
)
from f1_core.notifications.render import render


def test_event_id_is_deterministic() -> None:
    assert event_id("session_starting", 2025, 3, "Q") == "session_starting:2025:3:Q"
    assert event_id("session_starting", 2025, 3, "Q") == event_id("session_starting", 2025, 3, "Q")
    with pytest.raises(ValueError, match="unknown event type"):
        event_id("marketing_blast", 1)


def test_render_escapes_html_in_titles() -> None:
    event = NotificationEvent(
        id=event_id("favorite_driver_news", "abc"),
        type="favorite_driver_news",
        audience=Audience(favorites=(("driver", "leclerc"),)),
        data={"driver_name": "Leclerc", "driver_ref": "leclerc", "title": "<script>x()</script>"},
    )
    msg = render(event, "email")
    assert "<script>" not in msg.body_html
    assert "&lt;script&gt;" in msg.body_html
    assert msg.body_text == "<script>x()</script>"
    assert msg.url == "/news?driver=leclerc"


@pytest.mark.parametrize("etype", EVENT_TYPES)
def test_every_event_type_renders_with_a_same_origin_url(etype: EventType) -> None:
    data = {
        "race_name": "Monaco GP",
        "session_name": "Qualifying",
        "season": 2025,
        "round": 8,
        "minutes": 15,
        "points": 42,
        "driver_name": "Norris",
        "driver_ref": "norris",
        "title": "Headline",
    }
    msg = render(NotificationEvent(id="x", type=etype, audience=Audience(), data=data), "push")
    assert msg.subject and msg.body_text
    assert msg.url.startswith("/") and not msg.url.startswith("//")


def test_missing_data_does_not_crash_and_refs_are_url_quoted() -> None:
    event = NotificationEvent(
        id="x", type="favorite_driver_news", audience=Audience(), data={"driver_ref": "a b/../c"}
    )
    msg = render(event, "push")
    assert msg.url == "/news?driver=a%20b%2F..%2Fc"


def test_a_lock_reminder_names_the_time_so_it_may_arrive_late() -> None:
    def body(**data: str) -> str:
        event = NotificationEvent("x", "fantasy_lock_reminder", Audience(), data)
        return render(event, "push").body_text

    assert body(race_name="Monaco GP", expires_at="2025-05-24T16:00:00+02:00") == (
        "You can change your fantasy team for Monaco GP until 24 May, 14:00 UTC."
    )
    assert body() == "You can change your fantasy team for the race until qualifying starts."
