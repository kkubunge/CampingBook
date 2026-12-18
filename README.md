# CampingBook — 캠핑장 빈자리 이메일 → Slack 즉시 알림 시스템

홋타라카시 캠핑장([hottarakashicamp.com](https://hottarakashicamp.com/))의 공식 빈자리 알림 메일(**空室お知らせサービス**)이 도착하면, 이를 즉시 감지하여 **Slack(`AlramBot`)**으로 예약 링크와 함께 푸시 알림을 보내주는 프로젝트입니다.

> **설계 배경**
> 홋타라카시 캠핑장의 예약 캘린더(`www3.yadosys.com`)는 Cloudflare 안티봇 챌린지로 보호되어 있어 직접 크롤링 시 차단됩니다. 따라서 사이트에서 공식 제공하는 **空室お知らせサービス(빈자리 알림 메일)**를 Gmail로 수신하고, 이를 1분 단위로 감지해 Slack으로 중계하는 가장 안정적이고 차단 위험이 없는 방식으로 구현했습니다.

---

## 주요 구성

- **`gas/Code.gs` (추천 · 24시간 무인 실행)**: PC가 꺼져 있어도 Google 서버에서 1분마다 Gmail을 감시해 Slack 알림 전송 (`CampingBook_Notified` 라벨 및 개별 메시지 ID 기반 중복 방지, **미확인 시 1분 반복 알람**, **원클릭 알람 끄기/예약 완료**, **매일 07:00 일일 요약 로그**)
- **`src/` (로컬 Python 실행)**: Windows PC에서 IMAP(`imaplib`)으로 Gmail을 조회해 일본어 메일 파싱, 중복 방지, Slack Block Kit 알림 전송
- **`config.yaml`**: 캠핑장별 키워드, 사이트명, 원하는 특정 날짜(`target_dates`) 필터링 설정

---

## 사전 준비 (캠핑장 공식 빈자리 메일 신청)

1. 브라우저에서 [홋타라카시 캠핑장 예약 캘린더](https://www3.yadosys.com/reserve/ja/room/calendar/147/ehejfcebejdheigbgihfgpdn/all)에 접속합니다.
2. 원하는 만실 날짜/사이트를 클릭한 뒤 **「空室お知らせサービスを利用する」** 버튼을 눌러 본인의 Gmail 주소로 빈자리 알림을 등록합니다.

---

## 방법 1 (추천): Google Apps Script로 24시간 무인 실행

PC를 켜두지 않아도 Google 서버에서 1분마다 자동 감시합니다.

1. [script.google.com](https://script.google.com/) 접속 → **새 프로젝트** 생성
2. 기본 `Code.gs` 내용을 지우고 이 저장소의 [`gas/Code.gs`](gas/Code.gs) 전체 코드를 붙여넣고 저장
3. 좌측 **프로젝트 설정(⚙️)** → **스크립트 속성(Script Properties)** 에 아래 값 추가:

   | 속성 이름 | 필수 여부 | 설명 / 예시 |
   |---|---|---|
   | `SLACK_BOT_TOKEN` | 필수 | `AlramBot`의 `xoxb-...` 토큰 |
   | `SLACK_CHANNEL_ID` | 필수 | 알림을 받을 Slack 사용자 ID 또는 채널 ID (예: `U01UUJKEJ6Q`) |
   | `TARGET_DATES` | 선택 | 특정 날짜만 받고 싶을 때 입력 (예: `2027-03-19,2027-03-20`) |
   | `REPEAT_ALARM_INTERVAL_MIN` | 선택 | 미확인 반복 알람 간격(분), 기본값 `1` |
   | `REPEAT_ALARM_MAX_COUNT` | 선택 | 최대 반복 알람 횟수(폭주 방지), 기본값 `30` |
   | `GAS_WEB_APP_URL` | 선택 | 아래 웹 앱 배포 URL 입력 시 Slack 카드에 **[알람 끄기]** / **[예약 완료]** 버튼 자동 추가 |

4. 상단 함수 선택에서 **`testSlackNotification`** 선택 후 **실행** (최초 1회 Google 권한 승인 필요) → Slack 테스트 알림 수신 확인
   - 실제 빈자리 알림 카드와 예약 체크리스트·버튼을 미리 확인하려면 **`testSampleVacancyAlert`**도 실행해 보세요.
   - 1분 반복 알람 동작을 미리 시험하려면 **`testRepeatAlarmStart`** 실행 후 **`stopActiveAlarm`**(또는 Slack 버튼)으로 중지할 수 있습니다.
5. 상단 함수 선택에서 **`setupAllTriggers`** 선택 후 **실행** → **1분 감시 + 매일 오전 7시 일일 요약 로그** 트리거가 한 번에 등록됩니다.
6. *(선택 · 원클릭 알람 끄기 버튼 활성화)* 편집기 우측 상단 **배포 → 새 배포 → 유형: 웹 앱** → 실행 주체: **나**, 액세스 권한: **모든 사용자**로 배포한 뒤, 생성된 `/exec` URL을 스크립트 속성 `GAS_WEB_APP_URL`에 저장합니다.
7. *(수동 제어 함수)* Apps Script 편집기에서 직접 실행 가능:
   - `stopActiveAlarm`: 현재 울리는 반복 알람 즉시 중지
   - `markBookingCompleted`: 예약 완료 처리 (감시·반복알람·일일로그 중단)
   - `resumeMonitoring`: 예약 완료 상태 해제 및 감시 재개

---

## 방법 2: 로컬 Windows PC에서 Python 실행

1. `.env` 파일 설정 (`.env.example` 참고):
   - `SLACK_BOT_TOKEN`, `SLACK_CHANNEL_ID` 확인
   - `IMAP_EMAIL`: Gmail 주소
   - `IMAP_APP_PASSWORD`: Google 계정 → 보안 → **2단계 인증** → **앱 비밀번호**에서 16자리 발급 후 입력
2. Slack 연동 테스트:
   - `run_test_slack.bat` 실행 (또는 `.venv\Scripts\python.exe -m src.main --test-slack`)
3. 샘플 일본어 메일 파싱 테스트:
   - `.venv\Scripts\python.exe -m src.main --sample-test`
4. 실시간 감시 시작:
   - `run_monitor.bat` 실행 (60초 간격 반복 감시)
   - 1회만 확인하려면 `run_once.bat` 실행

---

## `config.yaml` 커스터마이징

- **특정 날짜만 알림 받기**: `target_dates: ["2026-12-20", "2026-12-26"]` 처럼 입력하면 해당 날짜가 포함된 메일만 알림을 보냅니다. 비워두면(`[]`) 모든 빈자리 메일을 알립니다.
- **다른 캠핑장 추가**: `campgrounds:` 아래에 동일한 형식으로 새 캠핑장 규칙을 추가할 수 있습니다.

---

## 단위 테스트 실행

```powershell
.\run_tests.bat
```
또는:
```powershell
.\.venv\Scripts\pytest.exe -v
```
