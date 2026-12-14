"""IMAP(SSL) 기반 Gmail 최근 메일 안전 조회 클라이언트."""

from __future__ import annotations

import imaplib
from datetime import datetime, timedelta
from typing import List

from src.mail_parser import ParsedEmail, parse_raw_email


class ImapMailClient:
    """이메일 읽음 상태를 변경하지 않고(BODY.PEEK[]) 최근 메일을 조회하는 클라이언트."""

    def __init__(
        self,
        host: str,
        port: int,
        email_address: str,
        app_password: str,
        mailbox: str = "INBOX",
    ) -> None:
        self.host = host
        self.port = port
        self.email_address = email_address
        self.app_password = app_password
        self.mailbox = mailbox

    def fetch_recent_emails(self, lookback_days: int = 3) -> List[ParsedEmail]:
        """최근 lookback_days일 이내에 수신된 이메일 목록을 반환한다."""
        since_dt = datetime.now() - timedelta(days=max(1, lookback_days) - 1)
        since_str = since_dt.strftime("%d-%b-%Y")

        conn = imaplib.IMAP4_SSL(self.host, self.port)
        emails: List[ParsedEmail] = []
        try:
            conn.login(self.email_address, self.app_password)
            status, _ = conn.select(self.mailbox, readonly=True)
            if status != "OK":
                raise RuntimeError(f"메일함 선택 실패: {self.mailbox}")

            status, data = conn.uid("search", None, f"(SINCE {since_str})")
            if status != "OK" or not data or not data[0]:
                return []

            uids = data[0].split()
            for uid_bytes in uids:
                uid_str = uid_bytes.decode("ascii", errors="ignore")
                fetch_status, msg_data = conn.uid("fetch", uid_str, "(BODY.PEEK[])")
                if fetch_status != "OK" or not msg_data:
                    continue
                for item in msg_data:
                    if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
                        emails.append(parse_raw_email(item[1], uid=uid_str))
                        break
            return emails
        finally:
            try:
                conn.logout()
            except Exception:
                pass
