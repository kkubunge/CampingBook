"""SlackNotifier 단위 테스트."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.config import CampgroundRule
from src.mail_parser import (
    VacancyMatch,
    build_sample_vacancy_email,
    match_vacancy,
    parse_raw_email,
)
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
    payload = notifier.build_vacancy_payload(
        matched,
        translated_subject="[홋타라카시 캠핑장] 빈자리 알림 통지",
        body_summary="숙박일: 2026년 12월 20일(일)\n대상 사이트: 다이노지 사이트",
    )

    assert payload["channel"] == "U01UUJKEJ6Q"
    assert "[홋타라카시 캠핑장] 빈자리 알림 통지" in payload["text"]
    assert "https://www3.yadosys.com/" in payload["text"]
    assert payload["blocks"][0]["type"] == "header"
    assert any("메일 내용 정리" in str(b) for b in payload["blocks"])
    assert payload["blocks"][-1]["type"] == "actions"


def test_build_general_mail_payload_without_link():
    rule = CampgroundRule(
        id="hottarakashi",
        name="홋타라카시 캠핑장",
        reservation_url="https://www3.yadosys.com/reserve/ja/room/calendar/147/test",
    )
    parsed = parse_raw_email(build_sample_vacancy_email(), uid="2")
    general_match = VacancyMatch(rule=rule, email=parsed, is_vacancy=False)

    notifier = SlackNotifier("xoxb-test", "U01UUJKEJ6Q")
    payload = notifier.build_general_mail_payload(
        general_match,
        translated_subject="[홋타라카시 캠핑장] 빈 사이트 알림 신청을 접수했습니다",
        body_summary="■ 신청 내용\n・숙박 희망일: 2027년 3월 20일부터 1박",
    )

    assert payload["channel"] == "U01UUJKEJ6Q"
    assert "[홋타라카시 캠핑장] 빈 사이트 알림 신청을 접수했습니다" in payload["text"]
    assert "yadosys.com" not in payload["text"]
    assert any("메일 내용 정리" in str(b) for b in payload["blocks"])
    assert all(block["type"] != "actions" for block in payload["blocks"])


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
