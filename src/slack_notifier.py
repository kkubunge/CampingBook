"""Slack Web API(chat.postMessage) 기반 빈자리 알림 전송 모듈."""

from __future__ import annotations

import ssl
import time
from typing import Any, Dict, List, Optional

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

    def translate_text(self, text: str) -> str:
        """텍스트를 한국어로 번역한다. 실패 시 원문을 반환한다."""
        trimmed = (text or "").strip()
        if not trimmed:
            return ""
        try:
            response = self._session.get(
                "https://translate.googleapis.com/translate_a/single",
                params={
                    "client": "gtx",
                    "sl": "auto",
                    "tl": "ko",
                    "dt": "t",
                    "q": trimmed,
                },
                timeout=5,
            )
            response.raise_for_status()
            data = response.json()
            if isinstance(data, list) and data and isinstance(data[0], list):
                translated = "".join(
                    str(part[0]) for part in data[0] if isinstance(part, list) and part and part[0]
                ).strip()
                if translated:
                    return translated
        except Exception:
            pass
        return trimmed

    def translate_subject(self, subject: str) -> str:
        """이메일 제목을 한국어로 번역한다. 실패 시 원문을 반환한다."""
        return self.translate_text(subject) or "(제목 없음)"

    def build_general_mail_payload(
        self,
        match: VacancyMatch,
        translated_subject: Optional[str] = None,
        body_summary: Optional[str] = None,
    ) -> Dict[str, Any]:
        """일반 캠핑장 메일(번역된 제목 + 본문 정리, 예약 링크 제외)을 Slack 페이로드로 변환한다."""
        subject_text = (translated_subject or match.email.subject or "").strip() or "(제목 없음)"
        date_text = match.email.date_str or "-"
        blocks: List[Dict[str, Any]] = [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"📩 *홋타라카시 메일 도착*\n{subject_text}\n_수신: {date_text}_",
                },
            }
        ]
        summary_text = (body_summary or "").strip()
        if summary_text:
            blocks.append(
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*메일 내용 정리*\n{summary_text}",
                    },
                }
            )
        return {
            "channel": self.channel_id,
            "text": f"📩 [홋타라카시 메일] {subject_text}",
            "blocks": blocks,
            "unfurl_links": False,
        }

    def build_vacancy_payload(
        self,
        match: VacancyMatch,
        translated_subject: Optional[str] = None,
        body_summary: Optional[str] = None,
    ) -> Dict[str, Any]:
        """빈자리 매칭 결과를 Slack Block Kit 페이로드(번역 제목 + 본문 정리 + 예약 링크)로 변환한다."""
        subject_text = (translated_subject or match.email.subject or "").strip() or "(제목 없음)"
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

        reservation_url = match.reservation_url or match.rule.reservation_url
        fallback_text = (
            f"⛺ [빈자리 알림] {subject_text} | {reservation_url}"
            if reservation_url
            else f"⛺ [빈자리 알림] {subject_text}"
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
                    {"type": "mrkdwn", "text": f"*번역된 제목*\n{subject_text}"},
                    {"type": "mrkdwn", "text": f"*감지된 날짜*\n{dates_text}"},
                    {"type": "mrkdwn", "text": f"*감지된 사이트*\n{sites_text}"},
                    {"type": "mrkdwn", "text": f"*수신 시각*\n{match.email.date_str or '-'}"},
                ],
            },
        ]

        summary_text = (body_summary or "").strip()
        if summary_text:
            blocks.append(
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*메일 내용 정리*\n{summary_text}",
                    },
                }
            )

        if reservation_url:
            blocks.append(
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*예약 링크*\n<{reservation_url}|예약 페이지 열기>",
                    },
                }
            )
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

    def send_email_alert(
        self,
        match: VacancyMatch,
        translated_subject: Optional[str] = None,
        body_summary: Optional[str] = None,
    ) -> Dict[str, Any]:
        """빈자리 알림 여부에 따라 적절한 Slack 알림을 전송한다."""
        if match.is_vacancy:
            payload = self.build_vacancy_payload(
                match,
                translated_subject=translated_subject,
                body_summary=body_summary,
            )
        else:
            payload = self.build_general_mail_payload(
                match,
                translated_subject=translated_subject,
                body_summary=body_summary,
            )
        return self._post(payload)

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
