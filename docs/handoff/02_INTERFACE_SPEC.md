# 02. CampingBook 인터페이스 및 프로토콜 명세

## 1. 외부 API · 통신 프로토콜 명세

### 1.1 Slack Web API (`chat.postMessage`)
- **엔드포인트**: `POST https://slack.com/api/chat.postMessage`
- **인증 헤더**: `Authorization: Bearer <SLACK_BOT_TOKEN>` (`xoxb-...`), `Content-Type: application/json; charset=utf-8`
- **요청 바디**:
  ```json
  {
    "channel": "<SLACK_CHANNEL_ID>",
    "text": "폴백 텍스트",
    "blocks": [],
    "unfurl_links": false
  }
  ```
- **응답 검증**: HTTP 2xx AND JSON `ok === true` (불일치 시 Python `SlackNotificationError` / GAS `Error`).
- **타임아웃 · 재시도 (`SlackNotifier._post`)**:
  - `timeout = 15초`, `max_retries = 2` (총 3회 시도).
  - HTTP `429` → `Retry-After` 헤더(최대 10초 캡) 대기 후 재시도.
  - 기타 `RequestException`/`ValueError` → 선형 백오프 `1.5 * attempt`초 대기.
  - JSON `ok: false`는 재시도하지 않고 즉시 예외 발생.

### 1.2 Gmail IMAP (로컬 Python 전용)
- **접속 정보**: `IMAP4_SSL` (`IMAP_HOST=imap.gmail.com`, `IMAP_PORT=993`, `IMAP_MAILBOX=INBOX`)
- **인증**: `IMAP_EMAIL` + 16자리 Gmail 앱 비밀번호(`IMAP_APP_PASSWORD`)
- **명령 순서**: `SELECT INBOX (readonly=True)` → `UID SEARCH (SINCE dd-Mon-YYYY)` → `UID FETCH <uid> (BODY.PEEK[])` (원본 읽음 상태 보존)

### 1.3 번역 API
- **GAS (주력)**: 내장 `LanguageApp.translate(text, "", "ko")` (실패 시 원문 유지 폴백).
- **로컬 Python (보조)**: 비공식 `GET https://translate.googleapis.com/translate_a/single` (`client=gtx&sl=auto&tl=ko&dt=t&q=<text>`, `timeout=5초`). 모든 예외 시 원문 반환 폴백.

### 1.4 GAS Web App 원클릭 제어 엔드포인트
- **엔드포인트**: `GET <GAS_WEB_APP_URL>?action=<ack|booked|resume>&token=<ACK_SECRET>`
- **인증**: `ScriptProperties["ACK_SECRET"]` UUID와 쿼리 `token` 일치 검사 (불일치 시 "인증 실패" HTML 반환).
- **동작**:
  - `ack`: `ACTIVE_ALARM_STATE` 삭제(반복 알람 중지) + Slack 확인 메시지 전송.
  - `booked`: `ACTIVE_ALARM_STATE` 삭제 + `BOOKING_COMPLETED = "true"` 설정(감시 영구 중지).
  - `resume`: `BOOKING_COMPLETED = "false"` 설정(감시 재개).

## 2. 데이터 구조 · 설정 · 상태 스키마

### 2.1 `config.yaml` 스키마 (로컬 Python 전용)
```yaml
campgrounds:
  - id: string
    name: string
    reservation_url: string
    plan_calendar_url: string
    main_url: string
    sender_keywords: [string]
    campground_keywords: [string]
    vacancy_keywords: [string]
    exclude_keywords: [string]
    site_keywords: [string]
    target_dates: ["YYYY-MM-DD"] # 빈 배열이면 전체 날짜 허용
```

### 2.2 중복 방지 상태 및 GAS 속성 스키마
- **로컬 `data/notified_messages.json`** (`StateStore`, 최대 `2000`건 FIFO):
  - 키 생성: `Message-ID` 존재 시 `msgid:<id>`, 없으면 `hash:<sha256("uid|sender|subject|date_str")[:24]>`.
  - 원자적 저장: `.tmp` 파일 작성 후 `os.replace()`.
  ```json
  {
    "notified": {
      "msgid:<...@yadosys.com>": {
        "campground_id": "hottarakashi",
        "is_vacancy": true,
        "subject": "...",
        "translated_subject": "...",
        "dates": ["2026年12月20日"],
        "sites": ["ダイノジサイト"],
        "notified_at": "2026-12-20T00:00:00+00:00"
      }
    }
  }
  ```
- **GAS Script Properties 자동 관리 JSON 키**:
  - `NOTIFIED_MESSAGE_IDS`: `["<gmail_msg_id>", ...]` (최근 최대 `200`건 유지)
  - `ACTIVE_ALARM_STATE`: `{"id","subject","dates","sites","reservationUrl","createdAtMs","lastSentAtMs","count","isPriorityMatch"}`
  - `DAILY_STATS`: `{"periodStartAt","checks","vacancyMails","generalMails","repeatAlarms","errors","lastCheckAt"}`
  - `BOOKING_COMPLETED` (`"true"`/`"false"`), `CONSECUTIVE_ERRORS`, `ERROR_ALERT_SENT`, `ACK_SECRET`

### 2.3 에러 격리 규칙
- **GAS 연속 오류 경보 (`recordErrorAndNotifyIfNeeded_`)**: 예외 발생 시 `DAILY_STATS.errors++`, `CONSECUTIVE_ERRORS++`. 연속 3회 이상 도달 시 1회만 Slack 경고 발송(`ERROR_ALERT_SENT="true"`), 다음 정상 실행 시 초기화.
- **로컬 `--loop` 격리**: 폴링 1회 예외 발생 시 `logger.exception` 기록 후 다음 주기로 계속 진행(`KeyboardInterrupt`만 종료).

## 3. 모듈 경계 (Boundary) 시그니처
- `load_config(base_dir: Optional[Path]=None, env_file: Optional[Path]=None, config_file: Optional[Path]=None) -> AppConfig`
- `ImapMailClient.fetch_recent_emails(lookback_days: int=3) -> List[ParsedEmail]`
- `parse_raw_email(raw_bytes: bytes, uid: str="") -> ParsedEmail`
- `match_campground_email(parsed_email: ParsedEmail, rules: Iterable[CampgroundRule]) -> Optional[VacancyMatch]`
- `match_vacancy(parsed_email: ParsedEmail, rules: Iterable[CampgroundRule]) -> Optional[VacancyMatch]`
- `summarize_email_body(body: str, max_chars: int=700) -> str`
- `SlackNotifier.send_email_alert(match: VacancyMatch, translated_subject: Optional[str]=None, body_summary: Optional[str]=None) -> Dict[str, Any]`
- `StateStore.build_message_key(parsed: ParsedEmail) -> str`, `is_notified(key: str) -> bool`, `mark_notified(key: str, metadata: Optional[Dict[str, Any]]=None) -> None`

## 4. 필요 API 키 · 토큰 · 시크릿 참조표 (평문 금지)

| 키 / 속성명 | 용도 | 저장 위치 | 공통 참고 |
| :--- | :--- | :--- | :--- |
| `SLACK_BOT_TOKEN` | Slack `chat.postMessage` Bot OAuth 토큰 | 로컬 `.env`, GAS Script Properties | `GoogleAI_PJT\token.txt` (`AlramBot`) |
| `SLACK_CHANNEL_ID` | 알림 수신 Slack 사용자/채널 ID | 로컬 `.env`, GAS Script Properties | `GoogleAI_PJT\token.txt` (`Slack User ID`) |
| `IMAP_EMAIL` / `IMAP_APP_PASSWORD` | 로컬 Python Gmail IMAP 조회용 | 로컬 `.env` | 사용자 Gmail 16자리 앱 비밀번호 |
| `IMAP_HOST` / `IMAP_PORT` / `IMAP_MAILBOX` | IMAP 접속 설정 (기본 `imap.gmail.com:993/INBOX`) | 로컬 `.env` | 선택 |
| `POLL_INTERVAL_SECONDS` / `LOOKBACK_DAYS` / `LOG_LEVEL` | 로컬 폴링 간격(최소 10초)·조회일수(최소 1일)·로그레벨 | 로컬 `.env` | 선택 |
| `TARGET_DATES` | 감시 대상 날짜 (`YYYY-MM-DD`, 쉼표 구분) | GAS Script Properties | 선택 |
| `REPEAT_ALARM_INTERVAL_MIN` / `REPEAT_ALARM_MAX_COUNT` | 반복 알람 간격(기본 1분)·최대 횟수(기본 30회) | GAS Script Properties | 선택 |
| `GAS_WEB_APP_URL` | Slack 버튼 클릭 콜백용 GAS `/exec` URL | GAS Script Properties | 배포 후 등록 |

## 5. 타 프로젝트 이식 및 재사용 가이드
- **즉시 재사용 가능한 모듈**:
  - `src/slack_notifier.py`의 `_SystemSSLAdapter`: Windows 사내 프록시 환경 `CERTIFICATE_VERIFY_FAILED` 회피용 OS 인증서 어댑터.
  - `src/state_store.py`: 파일 기반 원자적 중복 방지 저장소.
  - `gas/Code.gs` 패턴: Gmail 1분 감시 + Slack 반복 알람 + Web App 원클릭 제어 템플릿.
- **이식 시 변경할 Config 및 하드코딩 제약**:
  - 로컬 `src/`: `config.yaml`에 캠핑장 추가 가능. 단, `src/mail_parser.py`의 `"yadosys.com"`/`"hottarakashicamp.com"` 우선 도메인, `_BODY_FOOTER_MARKERS`(`"■株式会社通"`, `"〒405-0036"`), `src/slack_notifier.py` 일반 메일 헤더 문구(`"홋타라카시 메일 도착"`), `src/config.py` 기본 `SLACK_CHANNEL_ID`는 하드코딩되어 있으므로 일반화 시 규칙 필드로 분리 필요.
  - 클라우드 `gas/Code.gs`: `config.yaml`을 읽지 않으므로 파일 상단 전역 상수(`DEFAULT_RESERVATION_URL`, `PLAN_CALENDAR_URL`, `PREFERRED_DATES`, `PRIORITY_SITES`, `BOOKING_GUIDE_TEXT`, `CAMPGROUND_KEYWORDS`, `VACANCY_KEYWORDS`, `EXCLUDE_KEYWORDS`, `SITE_KEYWORDS`, `GmailApp.search` 쿼리, 일일 요약 텍스트)를 모두 직접 교체해야 함.
