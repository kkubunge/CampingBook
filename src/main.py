"""CampingBook 메인 실행 진입점."""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional, Sequence

from src.config import AppConfig, load_config
from src.imap_client import ImapMailClient
from src.mail_parser import (
    build_sample_vacancy_email,
    match_campground_email,
    match_vacancy,
    parse_raw_email,
    summarize_email_body,
)
from src.slack_notifier import SlackNotifier
from src.state_store import StateStore


def setup_logging(log_file: Path, level_name: str = "INFO") -> logging.Logger:
    """콘솔 및 회전 파일 로거를 구성한다."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    level = getattr(logging, level_name.upper(), logging.INFO)

    logger = logging.getLogger("camping_book")
    logger.setLevel(level)
    logger.handlers.clear()

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    file_handler = RotatingFileHandler(
        log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger


def run_once(
    cfg: AppConfig,
    logger: logging.Logger,
    dry_run: bool = False,
) -> int:
    """IMAP 메일함을 1회 조회하여 신규 빈자리 메일이 있으면 Slack으로 전송한다."""
    cfg.validate_imap()
    if not dry_run:
        cfg.validate_slack()

    imap_client = ImapMailClient(
        host=cfg.imap_host,
        port=cfg.imap_port,
        email_address=cfg.imap_email,
        app_password=cfg.imap_app_password,
        mailbox=cfg.imap_mailbox,
    )
    store = StateStore(cfg.state_file)
    notifier = SlackNotifier(cfg.slack_bot_token, cfg.slack_channel_id)

    emails = imap_client.fetch_recent_emails(lookback_days=cfg.lookback_days)
    logger.info("최근 %d일 메일 %d건 조회 완료", cfg.lookback_days, len(emails))

    sent_count = 0
    for parsed in emails:
        key = store.build_message_key(parsed)
        if store.is_notified(key):
            continue

        matched = match_campground_email(parsed, cfg.campgrounds)
        if not matched:
            continue

        if dry_run:
            logger.info(
                "[DRY-RUN] 캠핑장 메일 감지(빈자리=%s): %s | 날짜=%s | 사이트=%s",
                matched.is_vacancy,
                matched.email.subject,
                matched.detected_dates,
                matched.detected_sites,
            )
            sent_count += 1
            continue

        translated_subject = notifier.translate_subject(matched.email.subject)
        raw_summary = summarize_email_body(matched.email.body)
        body_summary = notifier.translate_text(raw_summary) if raw_summary else ""
        notifier.send_email_alert(
            matched,
            translated_subject=translated_subject,
            body_summary=body_summary,
        )
        store.mark_notified(
            key,
            {
                "campground_id": matched.rule.id,
                "is_vacancy": matched.is_vacancy,
                "subject": matched.email.subject,
                "translated_subject": translated_subject,
                "dates": matched.detected_dates,
                "sites": matched.detected_sites,
            },
        )
        sent_count += 1
        logger.info(
            "Slack 알림 발송 완료(빈자리=%s): %s",
            matched.is_vacancy,
            translated_subject,
        )

    return sent_count


def run_sample_test(
    cfg: AppConfig,
    logger: logging.Logger,
    send_sample: bool = False,
) -> int:
    """내장 일본어 샘플 메일로 파싱 및 Slack 페이로드 생성을 검증한다."""
    raw_bytes = build_sample_vacancy_email(charset="utf-8")
    parsed = parse_raw_email(raw_bytes, uid="sample-1")
    matched = match_vacancy(parsed, cfg.campgrounds)
    if not matched:
        logger.error("샘플 메일이 캠핑장 규칙에 매칭되지 않았습니다.")
        return 1

    notifier = SlackNotifier(cfg.slack_bot_token, cfg.slack_channel_id)
    payload = notifier.build_vacancy_payload(matched)
    print(json.dumps(payload, ensure_ascii=False, indent=2))

    if send_sample:
        cfg.validate_slack()
        notifier.send_vacancy_alert(matched)
        logger.info("샘플 빈자리 알림 Slack 전송 완료")
    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    """CLI 인자 파서를 생성한다."""
    parser = argparse.ArgumentParser(
        description="홋타라카시 캠핑장 공식 빈자리 메일 -> Slack 알림 시스템"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", help="IMAP 1회 조회 후 종료")
    mode.add_argument("--loop", action="store_true", help="주기적으로 IMAP 감시 반복")
    mode.add_argument("--test-slack", action="store_true", help="Slack 테스트 메시지 1건 발송")
    mode.add_argument(
        "--sample-test",
        action="store_true",
        help="내장 일본어 빈자리 메일 샘플로 파서/페이로드 검증",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Slack 발송 및 상태 기록 없이 매칭 결과만 출력",
    )
    parser.add_argument(
        "--send-sample",
        action="store_true",
        help="--sample-test 실행 시 실제 Slack으로도 전송",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI 진입점."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    cfg = load_config()
    logger = setup_logging(cfg.log_file, cfg.log_level)

    try:
        if args.test_slack:
            cfg.validate_slack()
            notifier = SlackNotifier(cfg.slack_bot_token, cfg.slack_channel_id)
            res = notifier.send_test_message()
            logger.info("Slack 테스트 메시지 전송 성공 (ts=%s)", res.get("ts"))
            return 0

        if args.sample_test:
            return run_sample_test(cfg, logger, send_sample=args.send_sample)

        if args.loop:
            logger.info(
                "CampingBook 모니터링 시작 (간격: %d초, 조회범위: %d일)",
                cfg.poll_interval_seconds,
                cfg.lookback_days,
            )
            while True:
                try:
                    sent = run_once(cfg, logger, dry_run=args.dry_run)
                    logger.info("폴링 1회 완료 (신규 알림 %d건)", sent)
                except KeyboardInterrupt:
                    raise
                except Exception as exc:
                    logger.exception("폴링 중 오류 발생: %s", exc)
                time.sleep(cfg.poll_interval_seconds)

        # 기본 동작: --once
        sent = run_once(cfg, logger, dry_run=args.dry_run)
        logger.info("1회 실행 완료 (신규 알림 %d건)", sent)
        return 0
    except KeyboardInterrupt:
        logger.info("사용자에 의해 모니터링이 중지되었습니다.")
        return 0
    except Exception as exc:
        logger.error("실행 오류: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
