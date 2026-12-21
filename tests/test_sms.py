"""Tests for preparing the modem SMS inbox for Home Assistant."""

import json
import unittest

from custom_components.u5g_control.sms import (
    MAX_ARCHIVED_MESSAGES,
    MAX_INBOX_MESSAGES,
    inbox_messages,
    merge_sms_archive,
    sms_messages,
)


def sms(message_id: str, timestamp: int, iccid: str = "sim-a") -> dict:
    return {
        "id": message_id,
        "from": "Test",
        "text": message_id,
        "timestamp": timestamp,
        "iccid": iccid,
    }


class SmsTests(unittest.TestCase):
    def test_messages_in_same_second_are_kept_without_duplicates(self):
        result = {"sms": [sms("one", 10), sms("two", 10), sms("one", 10)]}
        messages = inbox_messages(sms_messages(result, "sim-a"))
        self.assertEqual({message["text"] for message in messages}, {"one", "two"})
        self.assertEqual(len(messages), 2)
        self.assertEqual(set(messages[0]), {"sender", "text", "timestamp"})

    def test_only_recent_active_sim_messages_are_exposed(self):
        records = [sms(str(i), i) for i in range(1, MAX_INBOX_MESSAGES + 5)]
        records.extend([sms("other sim", 99, "sim-b"), {"text": "malformed"}])
        messages = inbox_messages(sms_messages({"sms": records}, "sim-a"))
        self.assertEqual(len(messages), MAX_INBOX_MESSAGES)
        self.assertEqual(messages[0]["timestamp"], MAX_INBOX_MESSAGES + 4)
        self.assertEqual(messages[-1]["timestamp"], 5)

    def test_empty_inbox_is_distinct_from_unsupported_response(self):
        self.assertEqual(sms_messages({"sms": []}, "sim-a"), {})
        self.assertIsNone(sms_messages({}, "sim-a"))

    def test_archive_preserves_messages_across_restart_and_modem_clear(self):
        result = {"sms": [sms("one", 10), sms("two", 10)]}
        messages = sms_messages(result, "sim-a")
        archive = merge_sms_archive({}, messages, "saved-sim")
        restored = json.loads(json.dumps(archive))
        self.assertEqual(merge_sms_archive(restored, {}, "saved-sim"), archive)
        self.assertEqual(merge_sms_archive(restored, messages, "saved-sim"), archive)
        self.assertEqual(len(inbox_messages(restored)), 2)

    def test_archive_merges_full_poll_before_capping(self):
        records = [sms(str(i), i) for i in range(1, MAX_ARCHIVED_MESSAGES + 5)]
        messages = sms_messages({"sms": records}, "sim-a")
        archive = merge_sms_archive({}, messages, "saved-sim")
        self.assertEqual(len(archive), MAX_ARCHIVED_MESSAGES)
        self.assertEqual(min(message["timestamp"] for message in archive.values()), 5)
