# 01. CampingBook 시스템 아키텍처

## 1. 프로젝트 개요
- **목적**: 홋타라카시 캠핑장(`hottarakashicamp.com` / `www3.yadosys.com`)의 공식 빈자리 알림 메일(`空室お知らせサービス`)을 1분 주기로 감시하여 일본어 본문을 정리·한국어 번역한 뒤 Slack(`AlramBot`)으로 즉시·반복 알림을 전송하는 시스템.
- **운영 구조**: 24시간 클라우드 무인 실행을 위한 **Google Apps Script(`gas/Code.gs`, 주력)**와 로컬 PC 검증/테스트용 **Python IMAP(`src/`, 보조)**의 이중 런타임 구조.
- **GitHub 저장소**: `https://github.com/kkubunge/CampingBook.git` (기본 브랜치: `main`)

## 2. 실행 및 빌드 환경

| 항목 | Google Apps Script (주력 · 클라우드) | Python IMAP (보조 · 로컬) |
| :--- | :--- | :--- |
| 런타임 | V8 런타임 (`gas/Code.gs`, 1,216줄) | Python `3.12.10` (`.venv`) |
| 주요 서비스/라이브러리 | `GmailApp`, `PropertiesService`, `ScriptApp`, `UrlFetchApp`, `LanguageApp`, `HtmlService`, `Utilities`, `Session` | `requests>=2.31.0` (`2.34.2`), `python-dotenv>=1.0.0` (`1.2.4`), `PyYAML>=6.0.0` (`6.0.4`), `pytest>=8.0.0` (`9.2.0`) |
| 테스트 설정 | Apps Script 편집기 내 수동 `test*` 함수 | `pyproject.toml` (`pythonpath = ["."]`, `testpaths = ["tests"]`) |
| 스케줄링 | 1분 감시 트리거 + 매일 07:00 KST 일일 요약 트리거 | Windows 배치 또는 CLI `--loop` (기본 60초) |

### 주요 실행 명령어
- **Google Apps Script (클라우드 무인)**:
  - 최초 1회: `setupAllTriggers()` 실행 (1분 감시 + 07시 일일 요약 트리거 등록, `ACK_SECRET` UUID 생성)
  - 웹 앱 배포: `배포 → 새 배포 → 웹 앱 (실행 주체: 나, 액세스: 모든 사용자)` → `/exec` URL을 Script Property `GAS_WEB_APP_URL`에 등록
  - 수동 제어: `stopActiveAlarm()`, `markBookingCompleted()`, `resumeMonitoring()`
  - 내장 검증: `testSlackNotification()`, `testSampleVacancyAlert()`, `testSampleGeneralMailAlert()`, `testRepeatAlarmStart()`
- **로컬 Python CLI / 배치**:
  ```powershell
  # 실시간 반복 감시 (기본 60초 간격)
  .\run_monitor.bat
  .\.venv\Scripts\python.exe -m src.main --loop

  # 1회 조회 실행 (드라이런은 --dry-run 추가)
  .\run_once.bat
  .\.venv\Scripts\python.exe -m src.main --once --dry-run

  # Slack 연동 및 내장 샘플 일본어 메일 파싱 테스트
  .\run_test_slack.bat
  .\.venv\Scripts\python.exe -m src.main --sample-test

  # 단위 테스트 (16건)
  .\run_tests.bat
  .\.venv\Scripts\pytest.exe -v
  ```

## 3. 디렉터리 트리
```text
CampingBook/
├── gas/
│   └── Code.gs                  # GAS 24시간 감시·반복알람·웹앱·일일요약 통합 스크립트 (1,216줄)
├── src/
│   ├── __init__.py              # 패키지 마커
│   ├── config.py                # .env 및 config.yaml 로더 (AppConfig, CampgroundRule)
│   ├── imap_client.py           # IMAP4_SSL(BODY.PEEK[]) 읽기 전용 메일 조회 클라이언트
│   ├── mail_parser.py           # 다중 일본어 인코딩 디코딩, 빈자리/일반 판별, 본문 요약
│   ├── slack_notifier.py        # OS SSL 어댑터, 비공식 Google 번역, Slack Block Kit 전송
│   ├── state_store.py           # JSON 원자적 저장 기반 중복 알림 방지 저장소
│   └── main.py                  # CLI 진입점 (--once/--loop/--test-slack/--sample-test/--dry-run)
├── tests/
│   ├── test_mail_parser.py      # 메일 파싱·일본어 인코딩·신청접수 제외·빈자리/일반 분류 (10건)
│   ├── test_slack_notifier.py   # Block Kit 페이로드 및 Mock 전송/오류 처리 (4건)
│   └── test_state_store.py      # 영속성 및 Message-ID/해시 키 중복 방지 (2건)
├── config.yaml                  # 캠핑장 매칭 규칙 (발신자/키워드/제외어/사이트/대상날짜)
├── .env.example                 # 로컬 환경변수 템플릿 (.env는 .gitignore 제외)
├── .gitignore                   # .env, client_secret*.json, token.json, data/, logs/ 제외
├── pyproject.toml               # pytest 설정
├── requirements.txt             # Python 의존성 목록
├── run_monitor.bat / run_once.bat / run_tests.bat / run_test_slack.bat
├── logs/camping_book.log        # 회전 로그 (maxBytes=1MB, backupCount=3, 미추적)
└── data/notified_messages.json  # 로컬 중복 방지 상태 파일 (런타임 생성, 미추적)
```

## 4. 핵심 데이터 흐름

```mermaid
flowchart TD
  subgraph GAS["Google Apps Script (주력 · 클라우드 24시간)"]
    T1["1분 트리거: checkCampingVacancyEmails()"] --> B1{"BOOKING_COMPLETED == true?"}
    B1 -- "예" --> END1["즉시 종료"]
    B1 -- "아니오" --> G1["GmailApp.search (newer_than:1d)"]
    G1 --> D1["개별 msg.getId() vs NOTIFIED_MESSAGE_IDS 중복 차단"]
    D1 --> C1{"EXCLUDE 제외 && VACANCY 포함?"}
    C1 -- "예" --> V1["빈자리 알림: LanguageApp 번역 + 최우선 배지 판별"]
    C1 -- "아니오" --> N1["일반 메일 알림: 요약 번역 (버튼/반복 없음)"]
    V1 --> S1["Slack chat.postMessage + ACTIVE_ALARM_STATE 저장"]
    N1 --> S2["Slack chat.postMessage"]
    S1 --> L1["CampingBook_Notified 라벨 부착 + DAILY_STATS 누적"]
    S2 --> L1
    R1["Slack 버튼 클릭"] --> W1["GAS doGet(action=ack/booked/resume, token 검증)"]
    W1 --> U1["알람 해제 / 감시 중단 / 감시 재개"]
    T2["매일 07:00 KST: sendDailySummaryToSlack()"] --> S3["일일 점검·감지·오류 통계 발송 및 리셋"]
  end

  subgraph PY["로컬 Python IMAP (보조 · 테스트)"]
    P1["ImapMailClient (readonly + BODY.PEEK[])"] --> P2["parse_raw_email (일본어 인코딩 디코딩)"]
    P2 --> P3["StateStore 중복 검사 (Message-ID/SHA-256)"]
    P3 --> P4["match_campground_email (config.yaml)"]
    P4 --> P5["SlackNotifier (번역 + Block Kit 전송)"]
    P5 --> P6["StateStore.mark_notified (원자적 JSON 저장)"]
  end
```

## 5. 핵심 파일 · 클래스 · 함수 1줄 매핑표

| 파일 | 핵심 심볼 | 1줄 역할 |
| :--- | :--- | :--- |
| `gas/Code.gs` | `setupAllTriggers()` | 1분 감시 + 07시 일일 요약 트리거 일괄 등록 및 `ACK_SECRET` 생성 |
| `gas/Code.gs` | `checkCampingVacancyEmails()` | Gmail 검색·메시지 ID 중복차단·빈자리/일반 분류·Slack 전송·반복알람 처리 |
| `gas/Code.gs` | `doGet(e)` | Slack 원클릭 버튼용 웹 앱 엔드포인트(`ack`/`booked`/`resume`, `token` 검증) |
| `gas/Code.gs` | `processActiveRepeatAlarm_()` | 활성 빈자리 알람 경과 시간 확인 및 최대 횟수까지 1분 재알람 전송 |
| `gas/Code.gs` | `sendDailySummaryToSlack()` | 매일 07시 KST 일일 점검·감지·오류 통계 Slack 발송 및 카운터 리셋 |
| `gas/Code.gs` | `summarizeAndTranslateBody_()` | HTML 제거·하단 서명/상용구 스킵·700자 절삭 후 `LanguageApp` 한국어 번역 |
| `src/config.py` | `CampgroundRule`, `AppConfig`, `load_config()` | `.env` + `config.yaml` 로드 및 Slack/IMAP 플레이스홀더 검증 |
| `src/imap_client.py` | `ImapMailClient.fetch_recent_emails()` | SSL IMAP readonly 접속 및 `BODY.PEEK[]`로 최근 N일 메일 수집 |
| `src/mail_parser.py` | `parse_raw_email()`, `match_campground_email()`, `summarize_email_body()` | 다중 일본어 인코딩 디코딩, HTML→텍스트(href 보존), 날짜/URL/사이트 추출 및 분류 |
| `src/slack_notifier.py` | `_SystemSSLAdapter`, `SlackNotifier` | OS 인증서 저장소 SSL 어댑터, 비공식 Google 번역, Block Kit 생성·재시도 전송 |
| `src/state_store.py` | `StateStore` | `Message-ID` 우선/SHA-256 해시 폴백 키, 최대 2,000건 FIFO, `.tmp`→`replace` 원자적 저장 |
| `src/main.py` | `run_once()`, `run_sample_test()`, `main()` | CLI 모드 라우팅, 회전 로그 설정, 폴링 루프 예외 격리 |
