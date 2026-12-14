"""이메일 파싱 및 일본어 빈자리 알림 매칭 모듈."""

from __future__ import annotations

import email
import html
import re
from dataclasses import dataclass, field
from datetime import datetime
from email.header import decode_header
from email.message import Message
from email.mime.text import MIMEText
from email.utils import formatdate, make_msgid
from typing import Iterable, List, Optional, Sequence, Tuple

from src.config import CampgroundRule

URL_PATTERN = re.compile(r"https?://[^\s<>'\"\)\]]+")
FULL_DATE_PATTERN = re.compile(
    r"(?P<year>20\d{2})\s*[년年/\-]\s*(?P<month>1[0-2]|0?[1-9])\s*[월月/\-]\s*(?P<day>[12]\d|3[01]|0?[1-9])\s*[일日]?"
)
MONTH_DAY_PATTERN = re.compile(
    r"(?<!\d)(?P<month>1[0-2]|0?[1-9])\s*[월月/]\s*(?P<day>[12]\d|3[01]|0?[1-9])\s*[일日]?"
)


@dataclass
class ParsedEmail:
    """파싱된 이메일 메타데이터 및 본문."""

    uid: str
    message_id: str
    sender: str
    subject: str
    date_str: str
    body: str


@dataclass
class VacancyMatch:
    """빈자리 메일 매칭 결과."""

    rule: CampgroundRule
    email: ParsedEmail
    detected_dates: List[str] = field(default_factory=list)
    normalized_dates: List[str] = field(default_factory=list)
    detected_sites: List[str] = field(default_factory=list)
    reservation_url: str = ""
    matched_keywords: List[str] = field(default_factory=list)


def _decode_bytes(raw: bytes, charset: Optional[str]) -> str:
    candidates = [charset, "utf-8", "iso-2022-jp", "cp932", "shift_jis", "euc-jp"]
    for enc in candidates:
        if not enc:
            continue
        try:
            return raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="replace")


def decode_mime_header(value: Optional[str]) -> str:
    """MIME 인코딩된 이메일 헤더를 문자열로 디코딩한다."""
    if not value:
        return ""
    parts: List[str] = []
    for chunk, charset in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(_decode_bytes(chunk, charset))
        else:
            parts.append(str(chunk))
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def _html_to_text(raw_html: str) -> str:
    cleaned = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw_html)
    # <a> 태그의 href URL은 태그 제거 전에 텍스트로 보존한다.
    cleaned = re.sub(
        r"""(?is)<a\b[^>]*?href\s*=\s*['"](https?://[^'"]+)['"][^>]*>(.*?)</a>""",
        r"\2 (\1)",
        cleaned,
    )
    cleaned = re.sub(r"(?i)<br\s*/?>", "\n", cleaned)
    cleaned = re.sub(r"(?i)</(p|div|tr|li|h[1-6])>", "\n", cleaned)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in cleaned.splitlines()]
    return "\n".join(line for line in lines if line)


def extract_email_body(msg: Message) -> str:
    """이메일 본문에서 text/plain을 우선 추출하고 없으면 HTML을 텍스트로 변환한다."""
    plain_parts: List[str] = []
    html_parts: List[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            disposition = str(part.get("Content-Disposition") or "").lower()
            if "attachment" in disposition:
                continue
            ctype = part.get_content_type()
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            text = _decode_bytes(payload, part.get_content_charset())
            if ctype == "text/plain":
                plain_parts.append(text.strip())
            elif ctype == "text/html":
                html_parts.append(text.strip())
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            text = _decode_bytes(payload, msg.get_content_charset())
            if msg.get_content_type() == "text/html":
                html_parts.append(text.strip())
            else:
                plain_parts.append(text.strip())
        else:
            raw_payload = msg.get_payload()
            if isinstance(raw_payload, str):
                plain_parts.append(raw_payload.strip())

    if plain_parts:
        return "\n\n".join(p for p in plain_parts if p)
    if html_parts:
        return "\n\n".join(_html_to_text(h) for h in html_parts if h)
    return ""


def parse_raw_email(raw_bytes: bytes, uid: str = "") -> ParsedEmail:
    """원시 RFC822 바이트를 ParsedEmail로 변환한다."""
    msg = email.message_from_bytes(raw_bytes)
    return ParsedEmail(
        uid=str(uid),
        message_id=decode_mime_header(msg.get("Message-ID")),
        sender=decode_mime_header(msg.get("From")),
        subject=decode_mime_header(msg.get("Subject")),
        date_str=decode_mime_header(msg.get("Date")),
        body=extract_email_body(msg),
    )


def _extract_dates(text: str) -> Tuple[List[str], List[str]]:
    """본문/제목에서 원문 날짜 문자열과 YYYY-MM-DD 정규화 날짜 목록을 추출한다."""
    raw_dates: List[str] = []
    normalized: List[str] = []

    for match in FULL_DATE_PATTERN.finditer(text):
        raw = match.group(0).strip()
        year = int(match.group("year"))
        month = int(match.group("month"))
        day = int(match.group("day"))
        norm = f"{year:04d}-{month:02d}-{day:02d}"
        if raw not in raw_dates:
            raw_dates.append(raw)
        if norm not in normalized:
            normalized.append(norm)

    if not raw_dates:
        for match in MONTH_DAY_PATTERN.finditer(text):
            raw = match.group(0).strip()
            if raw not in raw_dates:
                raw_dates.append(raw)

    return raw_dates, normalized


def _extract_reservation_url(text: str, rule: CampgroundRule) -> str:
    """본문 내 예약 URL을 우선 추출하고 없으면 규칙 기본 URL을 반환한다."""
    urls = [u.rstrip(".,;)>」』") for u in URL_PATTERN.findall(text)]
    for url in urls:
        lower = url.lower()
        if "yadosys.com" in lower or "hottarakashicamp.com" in lower:
            return url
    return urls[0] if urls else rule.reservation_url


def _contains_any(text_lower: str, keywords: Sequence[str]) -> List[str]:
    return [kw for kw in keywords if kw and kw.lower() in text_lower]


def match_vacancy(
    parsed_email: ParsedEmail,
    rules: Iterable[CampgroundRule],
) -> Optional[VacancyMatch]:
    """이메일이 캠핑장 빈자리 알림 조건에 부합하는지 판별한다."""
    sender_lower = parsed_email.sender.lower()
    combined = f"{parsed_email.subject}\n{parsed_email.body}"
    combined_lower = combined.lower()

    for rule in rules:
        # 1) 발신자 또는 캠핑장 키워드 확인
        sender_hits = _contains_any(sender_lower, rule.sender_keywords)
        camp_hits = _contains_any(combined_lower, rule.campground_keywords)
        if not sender_hits and not camp_hits:
            continue

        # 2) 제외 키워드(등록 완료, 예약 완료 등) 확인
        if _contains_any(combined_lower, rule.exclude_keywords):
            continue

        # 3) 빈자리 알림 키워드 확인
        vacancy_hits = _contains_any(combined_lower, rule.vacancy_keywords)
        if not vacancy_hits:
            continue

        # 4) 날짜, 사이트명, 예약 링크 추출
        detected_dates, normalized_dates = _extract_dates(combined)
        if rule.target_dates:
            target_set = set(rule.target_dates)
            if not any(d in target_set for d in normalized_dates):
                continue

        detected_sites = _contains_any(combined_lower, rule.site_keywords)
        reservation_url = _extract_reservation_url(combined, rule)

        return VacancyMatch(
            rule=rule,
            email=parsed_email,
            detected_dates=detected_dates,
            normalized_dates=normalized_dates,
            detected_sites=detected_sites,
            reservation_url=reservation_url,
            matched_keywords=vacancy_hits,
        )

    return None


def build_sample_vacancy_email(charset: str = "utf-8") -> bytes:
    """테스트용 홋타라카시 캠핑장 공식 빈자리 알림 메일 샘플 바이트를 생성한다."""
    body = (
        "ほったらかしキャンプ場 空室お知らせサービスをご利用いただきありがとうございます。\n\n"
        "ご登録いただいた日程に空室が出ましたのでお知らせいたします。\n"
        "宿泊日：2026年12月20日(日)\n"
        "対象サイト：ダイノジサイト / ぼっちサイト\n\n"
        "下記URLよりお早めにご予約ください。\n"
        "https://www3.yadosys.com/reserve/ja/room/calendar/147/ehejfcebejdheigbgihfgpdn/all\n"
    )
    msg = MIMEText(body, _subtype="plain", _charset=charset)
    msg["Subject"] = "【ほったらかしキャンプ場】空室お知らせ通知"
    msg["From"] = "ほったらかしキャンプ場 <noreply@yadosys.com>"
    msg["To"] = "kkubunge84@gmail.com"
    msg["Date"] = formatdate(datetime.now().timestamp(), localtime=True)
    msg["Message-ID"] = make_msgid(domain="yadosys.com")
    return msg.as_bytes()
