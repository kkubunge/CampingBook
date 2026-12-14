"""SlackNotifier 단위 테스트."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.config import CampgroundRule
from src.mail_parser import build_sample_vacancy_email, match_vacancy, parse_raw_email
from src.slack_notifier import SlackNotificationError, SlackNotifier


def test_build_vacancy_payload():
    rule = CampgroundRule(
        id="hottarakashi",
        name="홋타라카시 캠핑장",
        reservation_url="https://www3.yadosys.com/reserve/ja/room/calendar/147/test",
        sender_keywords=["yadosys.com"],
        campground_keywords=["ほったらかし"],
        vacancy_keywords=["空室お知らせ"],
        site_keywords=["ダイノジサイト"],
    )
    parsed = parse_raw_email(build_sample_vacancy_email(), uid="1")
    matched = match_vacancy(parsed, [rule])
    assert matched is not None

    notifier = SlackNotifier("xoxb-test", "U01UUJKEJ6Q")
    payload = notifier.build_vacancy_payload(matched)

    assert payload["channel"] == "U01UUJKEJ6Q"
    assert "홋타라카시" in payload["text"]
    assert payload["blocks"][0]["type"] == "header"
    assert payload["blocks"][-1]["type"] == "actions"


@patch("src.slack_notifier.requests.Session.post")
def test_send_test_message_success(mock_post: MagicMock):
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"ok": True, "ts": "12345.67890"}
    mock_post.return_value = response

    notifier = SlackNotifier("xoxb-test", "U01UUJKEJ6Q")
    res = notifier.send_test_message()

    assert res["ok"] is True
    assert mock_post.call_count == 1


@patch("src.slack_notifier.requests.Session.post")
def test_send_test_message_api_error(mock_post: MagicMock):
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"ok": False, "error": "channel_not_found"}
    mock_post.return_value = response

    notifier = SlackNotifier("xoxb-test", "U_INVALID", max_retries=0)
    with pytest.raises(SlackNotificationError, match="channel_not_found"):
        notifier.send_test_message()
