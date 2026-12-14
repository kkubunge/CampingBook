"""이메일 파서 및 빈자리 매칭 단위 테스트."""

from __future__ import annotations

from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from src.config import CampgroundRule
from src.mail_parser import (
    build_sample_vacancy_email,
    match_vacancy,
    parse_raw_email,
)


def _sample_rule(target_dates=None) -> CampgroundRule:
    return CampgroundRule(
        id="hottarakashi",
        name="홋타라카시 캠핑장",
        reservation_url="https://www3.yadosys.com/reserve/ja/room/calendar/147/ehejfcebejdheigbgihfgpdn/all",
        sender_keywords=["yadosys.com", "hottarakashi"],
        campground_keywords=["ほったらかし", "hottarakashi"],
        vacancy_keywords=["空室お知らせ", "空室が出ました", "空きが出ました"],
        exclude_keywords=["登録完了", "予約完了"],
        site_keywords=["ダイノジサイト", "ぼっちサイト", "芝サイト"],
        target_dates=target_dates or [],
    )


def test_parse_and_match_utf8_sample():
    raw = build_sample_vacancy_email(charset="utf-8")
    parsed = parse_raw_email(raw, uid="101")
    matched = match_vacancy(parsed, [_sample_rule()])

    assert matched is not None
    assert matched.rule.id == "hottarakashi"
    assert "2026-12-20" in matched.normalized_dates
    assert "ダイノジサイト" in matched.detected_sites
    assert "ぼっちサイト" in matched.detected_sites
    assert "yadosys.com" in matched.reservation_url


def test_parse_iso2022jp_html_email():
    msg = MIMEMultipart("alternative")
    msg["Subject"] = "【ほったらかしキャンプ場】空室が出ました"
    msg["From"] = "noreply@yadosys.com"
    msg["Message-ID"] = "<iso-test@yadosys.com>"
    html_body = (
        "<html><body>"
        "<p>2026年12月26日(土) 芝サイト に空きが出ました。</p>"
        "<a href='https://www3.yadosys.com/reserve/ja/room/calendar/147/test'>予約へ</a>"
        "</body></html>"
    )
    msg.attach(MIMEText(html_body, "html", "iso-2022-jp"))

    parsed = parse_raw_email(msg.as_bytes(), uid="102")
    matched = match_vacancy(parsed, [_sample_rule()])

    assert matched is not None
    assert "2026-12-26" in matched.normalized_dates
    assert "芝サイト" in matched.detected_sites
    assert matched.reservation_url == "https://www3.yadosys.com/reserve/ja/room/calendar/147/test"


def test_exclude_registration_confirmation_email():
    msg = MIMEText(
        "ほったらかしキャンプ場 空室お知らせサービスの登録完了のお知らせです。",
        "plain",
        "utf-8",
    )
    msg["Subject"] = "【ほったらかしキャンプ場】空室お知らせ 登録完了"
    msg["From"] = "noreply@yadosys.com"

    parsed = parse_raw_email(msg.as_bytes(), uid="103")
    matched = match_vacancy(parsed, [_sample_rule()])
    assert matched is None


def test_target_dates_filter():
    raw = build_sample_vacancy_email(charset="utf-8")
    parsed = parse_raw_email(raw, uid="104")

    assert match_vacancy(parsed, [_sample_rule(target_dates=["2026-12-21"])]) is None
    assert match_vacancy(parsed, [_sample_rule(target_dates=["2026-12-20"])]) is not None


def test_unrelated_email_not_matched():
    msg = MIMEText("안녕하세요. 일반 뉴스레터입니다.", "plain", "utf-8")
    msg["Subject"] = "주간 소식"
    msg["From"] = "news@example.com"

    parsed = parse_raw_email(msg.as_bytes(), uid="105")
    assert match_vacancy(parsed, [_sample_rule()]) is None
