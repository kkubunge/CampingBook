# 03. CampingBook 의사결정 기록(ADR) 및 함정/제약 (Do Not Touch)

## 1. 기술적 의사결정 (ADR)

### ADR-1. 직접 웹 크롤링 포기 → 공식 빈자리 알림 메일 중계 채택
- **배경**: 예약 시스템(`www3.yadosys.com`)이 Cloudflare 안티봇 챌린지로 보호되어 자동 크롤링이 차단됨.
- **결정**: 사이트 공식 `空室お知らせサービス` 이메일을 Gmail로 수신하고 1분 단위로 Slack에 중계.
- **효과**: 차단 위험 0%, 알림 지연 최소화, 유지보수 부담 대폭 감소.

### ADR-2. Google Apps Script(`gas/Code.gs`) 주력 런타임 채택
- **이유**: PC 전원 상태와 무관하게 Google 서버에서 무료로 `everyMinutes(1)` 실행 가능하며, `LanguageApp` 공식 번역 내장 및 `HtmlService` 웹 앱(`doGet`)으로 별도 서버 없이 Slack 원클릭 버튼(`[알람 끄기]`/`[예약 완료]`)을 구현할 수 있음.

### ADR-3. Windows OS 루트 인증서 어댑터 (`_SystemSSLAdapter`)
- **이유**: `requests` 기본 `certifi` 번들이 Windows/사내 프록시 루트 인증서를 인식하지 못해 발생하는 `SSL: CERTIFICATE_VERIFY_FAILED` 오류를 막기 위해 `ssl.create_default_context()` + `conn.ca_certs = None`으로 OS 신뢰 저장소를 강제 사용.

### ADR-4. 신청 접수 메일 제외 + 일반 메일/빈자리 메일 이중 알림 분리
- **이유**: 빈자리 알림 신청 확인 메일(`空サイトお知らせのお申込みを受付けました`) 본문에도 `"空きが発生"` 문구가 포함되어 빈자리로 오탐될 위험이 있었음.
- **결정**: `EXCLUDE_KEYWORDS`로 빈자리 경보/반복 알람은 차단하되, 메일 자체는 놓치지 않도록 버튼·반복알람 없는 경량 "일반 메일 도착" 카드로 별도 알림.

### ADR-5. IMAP `readonly=True` + `BODY.PEEK[]`
- **이유**: 백그라운드 폴링이 사용자의 Gmail 원본 읽음(Seen) 상태를 변경하지 않도록 보장.

## 2. 건드리면 안 되는 제약 (Do Not Touch)

1. **GAS Gmail 검색 쿼리에 `-label:CampingBook_Notified` 절대 사용 금지** (커밋 `448056f`):
   - Gmail은 동일 제목/발신자의 후속 빈자리 메일을 기존 스레드에 묶는다. 스레드 단위 라벨 제외를 쓰면 **같은 스레드에 새로 온 실제 빈자리 메일이 영구 누락**된다.
   - 검색은 반드시 `newer_than:1d`로 수행하고, 중복 차단은 스레드 내부 개별 `msg.getId()` + `NOTIFIED_MESSAGE_IDS`로 처리해야 한다. (`CampingBook_Notified` 라벨은 시각 표시 전용.)
2. **일본어 레거시 인코딩 디코딩 순서 유지 (`src/mail_parser.py`)**:
   - `_decode_bytes()` 후보 순서 `[charset, "utf-8", "iso-2022-jp", "cp932", "shift_jis", "euc-jp"]`와 `_html_to_text()`에서 태그 제거 전에 `<a href>` URL을 보존하는 순서를 유지할 것.
3. **GAS vs Python 기능 비대칭 인지 및 키워드 동시 동기화**:
   - 반복 알람, 최우선 날짜/사이트 강조, 예약 체크리스트, 원클릭 웹앱 버튼, 매일 07시 요약, 연속 3회 오류 경고는 **`gas/Code.gs`에만** 존재하고 `src/`에는 없다.
   - 키워드·제외어 수정 시 `config.yaml`과 `gas/Code.gs` 상단 배열을 반드시 양쪽 모두 갱신할 것.
4. **GAS 웹 앱 재배포 시 URL 변경 주의**:
   - "새 배포" 생성 시 `/exec` URL이 바뀌므로 기존 배포를 **배포 관리 → 수정 → 새 버전**으로 업데이트하거나 Script Property `GAS_WEB_APP_URL`을 함께 갱신할 것.
5. **GAS `ACTIVE_ALARM_STATE` 단일 슬롯 구조**:
   - 연속 2건 빈자리 메일이 도착하면 최초 알림은 모두 전송되나 반복 알람은 마지막 1건만 유지됨.
6. **`src/config.py` 플레이스홀더 검증 유지**:
   - `xoxb-your-`, `your-email@gmail.com`, `your-16-char-` 접두사 더미값 차단 로직 유지.
7. **`doGet` 보안 경계**:
   - 웹 앱은 `모든 사용자` 접근으로 배포되므로 `ACK_SECRET` UUID 검증을 제거하면 안 됨. URL 노출 시 Script Properties에서 `ACK_SECRET` 삭제 후 재실행하여 즉시 회전 가능.

## 3. 해결된 트러블슈팅 이력

| 증상 | 원인 | 해결책 |
| :--- | :--- | :--- |
| 동일 스레드 후속 빈자리 메일 누락 (`448056f`) | Gmail 검색 쿼리의 스레드 라벨 제외(`-label:`) | `newer_than:1d` 검색 + 개별 `msg.getId()` 기반 중복 차단으로 전환 |
| 신청 접수 메일이 빈자리 알람으로 오탐 | 본문에 `"空きが発生"` 문구 포함 | `!excluded && vacancy` 우선 규칙 적용 + 일반 메일 경량 카드 분리 |
| 로컬 실행 시 일본어 원문 그대로 수신 | 비공식 `translate.googleapis.com` 타임아웃(5초)/차단 | 예외 시 원문 폴백(정상 동작), 안정 번역은 GAS `LanguageApp` 사용 |
| Slack `channel_not_found` / `not_in_channel` | 잘못된 채널 ID 또는 봇 미초대 | DM은 사용자 ID(`U...`), 채널은 봇이 초대된 채널 ID(`C...`) 및 `chat:write` 권한 확인 |
