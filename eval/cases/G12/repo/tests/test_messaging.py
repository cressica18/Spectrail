import pytest
from channel import ChannelManager
from presence import PresenceTracker
from messages import filter_profanity

def test_create_channel_success():
    mgr = ChannelManager()
    status, record = mgr.create_channel("general", topic="General discussion")
    assert status == 201
    assert record["name"] == "general"

def test_profanity_filter_censors_words():
    filtered = filter_profanity("This is a spam message")
    assert filtered == "This is a **** message"

def test_user_presence_online():
    tracker = PresenceTracker()
    info = tracker.update_presence("user_101")
    assert info["status"] == "online"
