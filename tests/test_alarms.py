"""Tests for the map's alarms: rules on a recording, timed as a live system would know them."""

import json

from airspace_monitor.anomaly.rules import MIN_SILENCE_S, AnomalyEvent
from airspace_monitor.api.alarms import known_at_s, session_alarms
from airspace_monitor.api.messages import alarm_to_message
from airspace_monitor.sim.demo import demo_session


def test_a_signal_loss_is_known_only_after_the_minimum_silence() -> None:
    event = AnomalyEvent("sim001", "signal_loss", 1000, "silent for 190 s at 11000 m")
    assert known_at_s(event) == 1000 + MIN_SILENCE_S


def test_other_alarms_are_known_on_the_report_that_fires_them() -> None:
    for kind in ["general_emergency", "altitude_loss", "circling"]:
        assert known_at_s(AnomalyEvent("sim001", kind, 1000, "")) == 1000


def test_the_demo_alarms_come_in_the_order_they_become_known() -> None:
    frame, _ = demo_session()
    alarms = session_alarms(frame)
    # By start time the silence (dated at its last report) would come first; by the time
    # it is known, it comes third.
    assert [alarm.kind for alarm in alarms] == [
        "general_emergency",
        "altitude_loss",
        "signal_loss",
        "circling",
    ]
    known_s = [known_at_s(alarm) for alarm in alarms]
    assert known_s == sorted(known_s)


def test_the_message_is_stamped_with_the_known_time() -> None:
    event = AnomalyEvent("sim001", "altitude_loss", 1000, "lost 1500 m in 60 s")
    assert alarm_to_message(event) == {
        "type": "alarm",
        "icao24": "sim001",
        "kind": "altitude_loss",
        "time_s": 1000,
        "detail": "lost 1500 m in 60 s",
        "priority": "high",
    }


def test_a_signal_loss_message_does_not_tell_the_future() -> None:
    event = AnomalyEvent("sim001", "signal_loss", 1000, "silent for 190 s at 11000 m", "low")
    message = alarm_to_message(event)
    # At the alarm the silence has lasted MIN_SILENCE_S; how long it lasts is not known yet.
    assert "190" not in message["detail"]
    assert str(MIN_SILENCE_S) in message["detail"]
    assert message["time_s"] == 1000 + MIN_SILENCE_S
    assert message["priority"] == "low"


def test_every_demo_alarm_message_is_plain_json() -> None:
    frame, _ = demo_session()
    for alarm in session_alarms(frame):
        # numpy numbers would make the WebSocket send fail.
        json.dumps(alarm_to_message(alarm))
