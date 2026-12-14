"""환경 변수(.env) 및 캠핑장 규칙(config.yaml) 로더 모듈."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

import yaml
from dotenv import load_dotenv


@dataclass
class CampgroundRule:
    """캠핑장별 빈자리 메일 매칭 규칙."""

    id: str
    name: str
    reservation_url: str
    plan_calendar_url: str = ""
    main_url: str = ""
    sender_keywords: List[str] = field(default_factory=list)
    campground_keywords: List[str] = field(default_factory=list)
    vacancy_keywords: List[str] = field(default_factory=list)
    exclude_keywords: List[str] = field(default_factory=list)
    site_keywords: List[str] = field(default_factory=list)
    target_dates: List[str] = field(default_factory=list)


@dataclass
class AppConfig:
    """애플리케이션 전체 설정."""

    base_dir: Path
    slack_bot_token: str
    slack_channel_id: str
    imap_host: str
    imap_port: int
    imap_email: str
    imap_app_password: str
    imap_mailbox: str
    poll_interval_seconds: int
    lookback_days: int
    log_level: str
    state_file: Path
    log_file: Path
    campgrounds: List[CampgroundRule] = field(default_factory=list)

    def validate_slack(self) -> None:
        """Slack 발송에 필요한 설정을 검증한다."""
        if not self.slack_bot_token or self.slack_bot_token.startswith("xoxb-your-"):
            raise ValueError("SLACK_BOT_TOKEN이 설정되지 않았습니다. .env 파일을 확인하세요.")
        if not self.slack_channel_id:
            raise ValueError("SLACK_CHANNEL_ID가 설정되지 않았습니다. .env 파일을 확인하세요.")

    def validate_imap(self) -> None:
        """IMAP 접속에 필요한 설정을 검증한다."""
        if not self.imap_email or self.imap_email == "your-email@gmail.com":
            raise ValueError("IMAP_EMAIL이 설정되지 않았습니다. .env 파일을 확인하세요.")
        if not self.imap_app_password or self.imap_app_password.startswith("your-16-char-"):
            raise ValueError(
                "IMAP_APP_PASSWORD(Gmail 앱 비밀번호)가 설정되지 않았습니다. .env 파일을 확인하세요."
            )


def _to_str_list(value: object) -> List[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()]


def load_campground_rules(config_path: Path) -> List[CampgroundRule]:
    """YAML 파일에서 캠핑장 규칙 목록을 로드한다."""
    if not config_path.exists():
        raise FileNotFoundError(f"설정 파일을 찾을 수 없습니다: {config_path}")

    with config_path.open("r", encoding="utf-8") as fp:
        raw = yaml.safe_load(fp) or {}

    items = raw.get("campgrounds") or []
    rules: List[CampgroundRule] = []
    for item in items:
        rules.append(
            CampgroundRule(
                id=str(item.get("id", "campground")).strip(),
                name=str(item.get("name", "캠핑장")).strip(),
                reservation_url=str(item.get("reservation_url", "")).strip(),
                plan_calendar_url=str(item.get("plan_calendar_url", "")).strip(),
                main_url=str(item.get("main_url", "")).strip(),
                sender_keywords=_to_str_list(item.get("sender_keywords")),
                campground_keywords=_to_str_list(item.get("campground_keywords")),
                vacancy_keywords=_to_str_list(item.get("vacancy_keywords")),
                exclude_keywords=_to_str_list(item.get("exclude_keywords")),
                site_keywords=_to_str_list(item.get("site_keywords")),
                target_dates=_to_str_list(item.get("target_dates")),
            )
        )
    return rules


def load_config(
    base_dir: Optional[Path] = None,
    env_file: Optional[Path] = None,
    config_file: Optional[Path] = None,
) -> AppConfig:
    """프로젝트 설정(.env 및 config.yaml)을 로드한다."""
    root = Path(base_dir) if base_dir else Path(__file__).resolve().parent.parent
    dotenv_path = Path(env_file) if env_file else root / ".env"
    yaml_path = Path(config_file) if config_file else root / "config.yaml"

    if dotenv_path.exists():
        load_dotenv(dotenv_path=dotenv_path, override=False)

    campgrounds = load_campground_rules(yaml_path)

    return AppConfig(
        base_dir=root,
        slack_bot_token=os.getenv("SLACK_BOT_TOKEN", "").strip(),
        slack_channel_id=os.getenv("SLACK_CHANNEL_ID", "U01UUJKEJ6Q").strip(),
        imap_host=os.getenv("IMAP_HOST", "imap.gmail.com").strip(),
        imap_port=int(os.getenv("IMAP_PORT", "993")),
        imap_email=os.getenv("IMAP_EMAIL", "").strip(),
        imap_app_password=os.getenv("IMAP_APP_PASSWORD", "").strip(),
        imap_mailbox=os.getenv("IMAP_MAILBOX", "INBOX").strip(),
        poll_interval_seconds=max(10, int(os.getenv("POLL_INTERVAL_SECONDS", "60"))),
        lookback_days=max(1, int(os.getenv("LOOKBACK_DAYS", "3"))),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        state_file=root / "data" / "notified_messages.json",
        log_file=root / "logs" / "camping_book.log",
        campgrounds=campgrounds,
    )
