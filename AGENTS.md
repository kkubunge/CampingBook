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

## 5. 엔지니어링 분석·다안 검토 및 검증 규칙 (Project Engineering & Verification Rules)
- **성급한 실행 금지 (Think & Verify First)**: 코드 수정 전 `docs/handoff/` 4종, 실제 소스코드, 설정 파일, 로그, Git 커밋 이력을 직접 확인해 팩트(Fact) 기반으로만 진행할 것(추측·가정 금지).
- **다각도 개발 방향 검토 (Multi-Option Analysis)**: 기능 구현·버그 수정 시 최소 2~3가지 접근 방식(아키텍처·알고리즘·구현 패턴)을 도출해 ① 장점·기대 효과, ② 단점·잠재 리스크(사이드 이펙트·성능·유지보수), ③ 예외 상황(Edge Case)·장애 대응력을 비교한 뒤, 가장 확실하고 안전한 최적안을 스스로 확정·구현하고 선택 근거를 명시할 것.
- **꼼꼼한 검증 및 자기 비판 (Self-Critique & Regression)**: 비판적 시각(Devil's Advocate)으로 경계값, 비정상 입력, 통신 지연/타임아웃, 메모리 누수, 동시성(Race Condition), 기존 모듈 회귀(Regression) 및 본 파일의 Do Not Touch 위반 여부를 반드시 점검할 것.
- **작업 완료 후 최종 체크리스트 보고**: 모든 개발·수정 작업 보고 마지막에 아래 체크리스트 검증 결과를 요약할 것:
  - [ ] 기존 로직과의 충돌 및 사이드 이펙트 여부 확인 완료
  - [ ] 주요 예외 상황(Edge Case)에 대한 방어 코드/처리 반영 완료
  - [ ] 대안 비교를 통한 최적의 구조 선택 근거 명시 완료
