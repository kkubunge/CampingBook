"""Slack Web API(chat.postMessage) 기반 빈자리 알림 전송 모듈."""

from __future__ import annotations

import ssl
import time
from typing import Any, Dict, List

import requests
from requests.adapters import HTTPAdapter

from src.mail_parser import VacancyMatch

SLACK_POST_MESSAGE_URL = "https://slack.com/api/chat.postMessage"


class _SystemSSLAdapter(HTTPAdapter):
    """Windows 등 OS 시스템 인증서 저장소를 사용하는 requests HTTPS 어댑터."""

    def init_poolmanager(self, *args: object, **kwargs: object) -> object:
        kwargs["ssl_context"] = ssl.create_default_context()
        return super().init_poolmanager(*args, **kwargs)

    def cert_verify(
        self, conn: object, url: str, verify: object, cert: object
    ) -> None:
        super().cert_verify(conn, url, verify, cert)
        if verify is True:
            conn.ca_certs = None  # type: ignore[attr-defined]


class SlackNotificationError(RuntimeError):
    """Slack API 호출 실패 시 발생하는 예외."""


class SlackNotifier:
    """Slack Bot Token(xoxb-)으로 빈자리 알림 및 테스트 메시지를 전송한다."""

    def __init__(
        self,
        bot_token: str,
        channel_id: str,
        timeout: int = 15,
        max_retries: int = 2,
    ) -> None:
        self.bot_token = bot_token
        self.channel_id = channel_id
        self.timeout = timeout
        self.max_retries = max_retries
        self._session = requests.Session()
        self._session.mount("https://", _SystemSSLAdapter())

    def build_vacancy_payload(self, match: VacancyMatch) -> Dict[str, Any]:
        """빈자리 매칭 결과를 Slack Block Kit 페이로드로 변환한다."""
        dates_text = (
            ", ".join(match.detected_dates)
            if match.detected_dates
            else "메일 본문 확인 필요"
        )
        sites_text = (
            ", ".join(match.detected_sites)
            if match.detected_sites
            else "전체 / 본문 확인 필요"
        )
        preview = match.email.body.strip()
        if len(preview) > 500:
            preview = preview[:497] + "..."

        reservation_url = match.reservation_url or match.rule.reservation_url
        fallback_text = (
            f"[캠핑 빈자리 알림] {match.rule.name} | 날짜: {dates_text} | 사이트: {sites_text}"
        )

        blocks: List[Dict[str, Any]] = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"⛺ {match.rule.name} 빈자리 알림!",
                    "emoji": True,
                },
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*감지된 날짜*\n{dates_text}"},
                    {"type": "mrkdwn", "text": f"*감지된 사이트*\n{sites_text}"},
                    {"type": "mrkdwn", "text": f"*메일 제목*\n{match.email.subject or '(제목 없음)'}"},
                    {"type": "mrkdwn", "text": f"*수신 시각*\n{match.email.date_str or '-'}"},
                ],
            },
        ]

        if preview:
            blocks.append(
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*메일 본문 요약*\n```{preview}```",
                    },
                }
            )

        if reservation_url:
            blocks.append(
                {
                    "type": "actions",
                    "elements": [
                        {
                            "type": "button",
                            "text": {
                                "type": "plain_text",
                                "text": "예약 페이지 바로가기",
                                "emoji": True,
                            },
                            "style": "primary",
                            "url": reservation_url,
                        }
                    ],
                }
            )

        return {
            "channel": self.channel_id,
            "text": fallback_text,
            "blocks": blocks,
            "unfurl_links": False,
        }

    def _post(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.bot_token}",
            "Content-Type": "application/json; charset=utf-8",
        }
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 2):
            try:
                response = self._session.post(
                    SLACK_POST_MESSAGE_URL,
                    headers=headers,
                    json=payload,
                    timeout=self.timeout,
                )
                if response.status_code == 429:
                    retry_after = int(response.headers.get("Retry-After", "2"))
                    if attempt <= self.max_retries:
                        time.sleep(min(retry_after, 10))
                        continue
                response.raise_for_status()
                data = response.json()
                if not data.get("ok"):
                    raise SlackNotificationError(
                        f"Slack API 오류: {data.get('error', 'unknown_error')}"
                    )
                return data
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                if attempt <= self.max_retries:
                    time.sleep(1.5 * attempt)
                    continue
                raise SlackNotificationError(f"Slack 전송 실패: {exc}") from exc

        raise SlackNotificationError(f"Slack 전송 실패: {last_error}")

    def send_vacancy_alert(self, match: VacancyMatch) -> Dict[str, Any]:
        """빈자리 알림을 Slack으로 전송한다."""
        payload = self.build_vacancy_payload(match)
        return self._post(payload)

    def send_test_message(self) -> Dict[str, Any]:
        """AlramBot 연동 확인용 테스트 메시지를 전송한다."""
        payload = {
            "channel": self.channel_id,
            "text": "⛺ [CampingBook] AlramBot Slack 알림 연동 테스트가 정상적으로 완료되었습니다.",
            "blocks": [
                {
                    "type": "header",
                    "text": {
                        "type": "plain_text",
                        "text": "⛺ CampingBook 알림 테스트",
                        "emoji": True,
                    },
                },
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": (
                            "*AlramBot* Slack 알림 연동이 정상 작동 중입니다.\n"
                            "홋타라카시 캠핑장 공식 빈자리 메일(`空室お知らせサービス`)이 "
                            "수신되면 이 채널로 즉시 알림을 보내드립니다."
                        ),
                    },
                },
            ],
        }
        return self._post(payload)
