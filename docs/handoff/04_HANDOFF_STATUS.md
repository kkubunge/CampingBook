# 04. CampingBook 작업 인계서 (기준일: 2026-12-21)

## 1. 완료된 기능 범위
- **GAS 클라우드 24시간 1분 감시** (`gas/Code.gs`) 및 개별 메시지 ID 중복 방지.
- **이중 분류 알림**: 빈자리 알림 vs 일반 안내 메일 자동 분류, 일본어 본문 정리 및 한국어 번역.
- **최우선 조건 강조**: `PREFERRED_DATES`(`2027-03-19`, `2027-03-20`) 및 `PRIORITY_SITES`(구획 ⑨/①/②/③/⑧, 정상 ①/②) 배지 강조 및 예약 체크리스트(`BOOKING_GUIDE_TEXT`) 포함.
- **반복 알람 & 원클릭 제어**: 미확인 시 1분 간격 반복 알람(최대 30회), GAS Web App `doGet` 버튼(`[알람 끄기]`/`[예약 완료]`/`resume`).
- **모니터링/신뢰성**: 매일 07:00 KST 일일 점검·감지·오류 요약 로그, 연속 3회 오류 시 1회 Slack 경고.
- **로컬 Python 보조 도구**: IMAP(`BODY.PEEK[]`) 폴링, 원자적 JSON `StateStore`, 단위 테스트 16건 완비.

## 2. 미완성 / 알려진 한계 / TODO
- 실운영은 GAS 클라우드 기준이며 로컬 실행 디렉터리 `data/`는 미생성 상태.
- `gas/Code.gs`와 `config.yaml` 간 `site_keywords` 미세 차이 존재 (`gas/Code.gs`에만 번호 지정 사이트 `区画⑨`~`頂上サイト②` 포함).
- `src/mail_parser.py`의 `build_sample_vacancy_email()` 내 `msg["To"]`에 개인 이메일 주소 문자열이 샘플로 하드코딩되어 있음(외부 공개 시 `sample@example.com` 치환 권장).
- GAS 측 자동화 단위 테스트(Clasp/Jest 등)는 없음(Apps Script 편집기 내 `test*` 수동 실행으로 검증).
- 예약 완료(`BOOKING_COMPLETED="true"`) 시 1분 트리거 자체는 유지되나 즉시 조기 리턴함(완전 중지 시 트리거 수동 삭제).

## 3. 테스트 검증 방법

### 3.1 Python 단위 테스트 (2026-12-21 실측 통과: `16 passed in 0.70s`)
```powershell
cd d:\99_MyPJT\GoogleAI_PJT\CampingBook
.\.venv\Scripts\pytest.exe -v
```
- `tests/test_mail_parser.py` (10건): 메일 파싱, 일본어 인코딩, 신청접수 제외, 빈자리/일반 분류
- `tests/test_slack_notifier.py` (4건): Block Kit 페이로드(빈자리/일반), Mock 전송 및 오류 처리
- `tests/test_state_store.py` (2건): 영속성, Message-ID/해시 키 중복 방지
- **기대 출력**: `16 passed`

### 3.2 샘플 페이로드 검증 및 드라이런
```powershell
# 네트워크 전송 없는 샘플 메일 파싱·Block Kit JSON 출력 검증
.\.venv\Scripts\python.exe -m src.main --sample-test

# 실제 IMAP 조회 (Slack 전송 및 상태 저장 없음)
.\.venv\Scripts\python.exe -m src.main --once --dry-run
```
- **기대 출력**: `--sample-test`는 `channel`/`text`/`blocks` JSON 표준 출력 후 종료 코드 `0`, `--dry-run`은 `[DRY-RUN]` 로그만 출력하고 `data/notified_messages.json` 미변경.

### 3.3 GAS 수동 검증 (Apps Script 편집기)
- `testSlackNotification()` → 테스트 카드 수신
- `testSampleVacancyAlert()` → 최우선 빈자리 카드 + `[예약 페이지 바로가기]`/`[알람 끄기]`/`[예약 완료]` 버튼 수신
- `testSampleGeneralMailAlert()` → 일반 메일 정리 카드(버튼 없음) 수신
- `testRepeatAlarmStart()` → 1분 뒤 재알람 수신 확인 후 `stopActiveAlarm()` 또는 버튼으로 중지

## 4. 다음 개발 시작점 (Next Steps)
1. `config.yaml`의 `site_keywords`를 `gas/Code.gs`와 동기화하고, 필요 시 `src/`에도 우선순위 날짜 강조·반복 알람 기능 이식.
2. 타 캠핑장 추가 시 `gas/Code.gs`의 전역 상수를 `CAMPGROUNDS` 배열 구조로 리팩터링해 다중 캠핑장 지원.
3. 실제 예약 완료 시 `[예약 완료]` 버튼으로 감시 종료, 다음 시즌 재사용 시 `PREFERRED_DATES`/`TARGET_DATES`/`BOOKING_GUIDE_TEXT` 갱신 후 `resumeMonitoring()` 실행.
4. `src/mail_parser.py` 샘플 `To` 주소 일반화(`sample@example.com`).
