import pytest
from email_channel import EmailChannel
from sms_channel import SMSChannel
from slack_channel import SlackChannel
from dispatcher import NotificationDispatcher

def test_email_channel_dispatch():
    ch = EmailChannel()
    status, res = ch.send("alice@example.com", "Hello world")
    assert status == 200
    assert res["delivered"] is True

def test_sms_channel_truncation():
    ch = SMSChannel()
    long_msg = "x" * 200
    status, res = ch.send("+1234567890", long_msg)
    assert len(res["body"]) == 160

def test_slack_channel_markdown_format():
    ch = SlackChannel()
    status, res = ch.send("#dev", "System alert")
    assert status == 200
    assert "blocks" in res

def test_dispatcher_broadcasts_to_all_channels():
    disp = NotificationDispatcher([SMSChannel(), SlackChannel()])
    status, res = disp.broadcast("user_1", "Broadcast test")
    assert status == 200
    assert len(res) == 2

def test_send_with_fallback_recovery():
    disp = NotificationDispatcher([])
    status, res = disp.send_with_fallback(None, "user_1", "Fallback test")
    assert status == 200
    assert res["channel"] == "email"
