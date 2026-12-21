# CampingBook 에이전트 개발 규칙

## 1. 작업 전 필수 선독
이 프로젝트에서 코드를 수정하거나 기능을 추가하기 전에 반드시 아래 인수인계 문서 4종을 먼저 읽고 설계 의도와 제약을 확인하세요.
- `docs/handoff/01_ARCHITECTURE.md` — 전체 구조, GAS vs Python 이중 런타임, 파일 매핑
- `docs/handoff/02_INTERFACE_SPEC.md` — Slack/IMAP/Web App 프로토콜, 스키마, 시크릿 참조표
- `docs/handoff/03_DECISIONS_AND_GOTCHAS.md` — ADR 및 **Do Not Touch** 제약
- `docs/handoff/04_HANDOFF_STATUS.md` — 현재 상태, 테스트 방법, 다음 작업

## 2. 핵심 Do Not Touch 제약
- **GAS Gmail 검색에 `-label:CampingBook_Notified` 사용 금지**: 동일 스레드 후속 빈자리 메일이 영구 누락됨. 반드시 `newer_than:1d` + 개별 `msg.getId()` 중복 차단을 유지할 것.
- **키워드·제외어 수정 시 양쪽 동기화**: `config.yaml`(로컬 Python)과 `gas/Code.gs`(클라우드 GAS) 상수 배열을 함께 갱신할 것.
- **일본어 인코딩 디코딩 순서 및 `<a href>` 보존 순서 유지**: `src/mail_parser.py`의 `_decode_bytes()` 및 `_html_to_text()` 로직 변경 금지.
- **GAS 웹 앱 재배포 주의**: 새 배포 대신 기존 배포의 새 버전으로 업데이트(또는 `GAS_WEB_APP_URL` 동기화), `ACK_SECRET` 검증 제거 금지.

## 3. 작업 후 문서 현행화 및 Git 규칙
- 기능 변경·키워드 수정·버그 해결 후에는 `docs/handoff/`(특히 `03_DECISIONS_AND_GOTCHAS.md`, `04_HANDOFF_STATUS.md`)도 함께 업데이트할 것.
- 문서만 수정한 커밋에는 `[skip ci]` 태그를 포함할 것.

## 4. 시크릿 보안 규칙
- `.env`, `client_secret*.json`, `token.json` 및 공통 키 파일 `..\token.txt`의 실제 키/토큰 평문을 코드·문서·커밋에 절대 포함하지 말 것.
- 로컬 검증은 `.\.venv\Scripts\pytest.exe -v` 및 `--sample-test` / `--dry-run`을 우선 사용할 것.
