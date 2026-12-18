"""이메일 파서 및 빈자리 매칭 단위 테스트."""

from __future__ import annotations

from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from src.config import CampgroundRule, load_campground_rules
from src.mail_parser import (
    build_sample_vacancy_email,
    match_campground_email,
    match_vacancy,
    parse_raw_email,
    summarize_email_body,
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


def test_exclude_actual_hottarakashi_application_email():
    rules = load_campground_rules(Path(__file__).resolve().parent.parent / "config.yaml")
    body = (
        "※本メールは、株式会社通が運営する「ほったらかしキャンプ場」の"
        "空サイトお知らせサービスをお申込みいただいたお客様への自動返信メールです。\n\n"
        "本、空きサイトお知らせサービスは、ご宿泊希望日にご希望のサイトで空きが"
        "発生した際に、メールまたはお電話で、その旨をお知らせするサービスです。\n"
        "ご宿泊希望日：2027年3月20日から1泊\n"
        "ご希望のお部屋：区画サイト① 区画サイト②\n"
    )
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = "【ほったらかしキャンプ場】空サイトお知らせのお申込みを受付けました"
    msg["From"] = "ほったらかしキャンプ場 <system@yadosys.com>"

    parsed = parse_raw_email(msg.as_bytes(), uid="106")
    assert match_vacancy(parsed, rules) is None


def test_match_hottarakashi_empty_site_vacancy_email():
    rules = load_campground_rules(Path(__file__).resolve().parent.parent / "config.yaml")
    body = (
        "ほったらかしキャンプ場 空サイトお知らせサービスです。\n"
        "ご宿泊希望日：2027年3月20日(土)\n"
        "区画サイト① に空きが発生しました。\n"
        "https://www3.yadosys.com/reserve/ja/room/calendar/147/ehejfcebejdheigbgihfgpdn/all\n"
    )
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = "【ほったらかしキャンプ場】空サイトお知らせ"
    msg["From"] = "ほったらかしキャンプ場 <system@yadosys.com>"

    parsed = parse_raw_email(msg.as_bytes(), uid="107")
    matched = match_vacancy(parsed, rules)

    assert matched is not None
    assert "2027-03-20" in matched.normalized_dates
    assert "区画サイト" in matched.detected_sites


def test_match_direct_camp_gmail_vacancy():
    rules = load_campground_rules(Path(__file__).resolve().parent.parent / "config.yaml")
    body = (
        "2027年3月20日(土) 頂上サイト に空きが出ました。\n"
        "https://www3.yadosys.com/reserve/ja/room/calendar/147/ehejfcebejdheigbgihfgpdn/all\n"
    )
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = "ほったらかしキャンプ場 空きサイトのご案内"
    msg["From"] = "camp.hottarakashi@gmail.com"

    parsed = parse_raw_email(msg.as_bytes(), uid="108")
    matched = match_vacancy(parsed, rules)

    assert matched is not None
    assert "2027-03-20" in matched.normalized_dates
    assert "頂上サイト" in matched.detected_sites


def test_match_campground_email_flags_general_vs_vacancy():
    rules = load_campground_rules(Path(__file__).resolve().parent.parent / "config.yaml")

    app_msg = MIMEText(
        "ほったらかしキャンプ場 空サイトお知らせサービスのお申込みを受付けました。",
        "plain",
        "utf-8",
    )
    app_msg["Subject"] = "【ほったらかしキャンプ場】空サイトお知らせのお申込みを受付けました"
    app_msg["From"] = "ほったらかしキャンプ場 <system@yadosys.com>"
    general = match_campground_email(parse_raw_email(app_msg.as_bytes(), uid="109"), rules)

    assert general is not None
    assert general.is_vacancy is False
    assert general.reservation_url == ""

    vac_msg = MIMEText(
        "2027年3月20日(土) 区画サイト① に空きが発生しました。\n"
        "https://www3.yadosys.com/reserve/ja/room/calendar/147/ehejfcebejdheigbgihfgpdn/all",
        "plain",
        "utf-8",
    )
    vac_msg["Subject"] = "【ほったらかしキャンプ場】空サイトお知らせ"
    vac_msg["From"] = "ほったらかしキャンプ場 <system@yadosys.com>"
    vacancy = match_campground_email(parse_raw_email(vac_msg.as_bytes(), uid="110"), rules)

    assert vacancy is not None
    assert vacancy.is_vacancy is True
    assert "yadosys.com" in vacancy.reservation_url


def test_summarize_email_body_strips_boilerplate_and_footer():
    raw_body = (
        "※本メールは、株式会社通が運営する「ほったらかしキャンプ場」の空サイトお知らせサービスをお申込みいただいたお客様への自動返信メールです。\n"
        "--------------------------------------------------\n"
        "■お申込み内容\n"
        "・ご宿泊希望日 ： 2027年3月20日から1泊\n"
        "・ご希望のお部屋 ： 区画サイト① 区画サイト②\n"
        "--------------------------------------------------\n"
        "今後とも、ほったらかしキャンプ場をよろしくお願い致します。\n"
        "■株式会社通\nほったらかしキャンプ場\n住所：〒405-0036 山梨県山梨市矢坪1669-25"
    )
    summary = summarize_email_body(raw_body)

    assert "■お申込み内容" in summary
    assert "2027年3月20日" in summary
    assert "区画サイト" in summary
    assert "自動返信メールです" not in summary
    assert "株式会社通" not in summary
    assert "----" not in summary
