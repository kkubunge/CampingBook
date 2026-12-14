"""이미 알림을 보낸 이메일 ID를 저장해 중복 알림을 방지하는 상태 저장소."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from src.mail_parser import ParsedEmail


class StateStore:
    """JSON 파일 기반 알림 발송 이력 관리 클래스."""

    def __init__(self, file_path: Path, max_entries: int = 2000) -> None:
        self.file_path = Path(file_path)
        self.max_entries = max_entries
        self._records: Dict[str, Dict[str, Any]] = {}
        self.load()

    @staticmethod
    def build_message_key(parsed: ParsedEmail) -> str:
        """이메일의 고유 키를 생성한다(Message-ID 우선, 없으면 메타데이터 해시)."""
        if parsed.message_id:
            return f"msgid:{parsed.message_id}"
        seed = f"{parsed.uid}|{parsed.sender}|{parsed.subject}|{parsed.date_str}"
        digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:24]
        return f"hash:{digest}"

    def load(self) -> None:
        """저장 파일에서 이력을 불러온다."""
        if not self.file_path.exists():
            self._records = {}
            return
        try:
            with self.file_path.open("r", encoding="utf-8") as fp:
                data = json.load(fp)
            if isinstance(data, dict) and isinstance(data.get("notified"), dict):
                self._records = data["notified"]
            elif isinstance(data, dict):
                self._records = data
            else:
                self._records = {}
        except (json.JSONDecodeError, OSError):
            self._records = {}

    def is_notified(self, key: str) -> bool:
        """해당 키가 이미 알림 발송되었는지 확인한다."""
        return key in self._records

    def mark_notified(
        self,
        key: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """알림 발송 완료 상태로 기록하고 원자적으로 저장한다."""
        entry = dict(metadata or {})
        entry.setdefault("notified_at", datetime.now(timezone.utc).isoformat())
        self._records[key] = entry

        if len(self._records) > self.max_entries:
            overflow = len(self._records) - self.max_entries
            for old_key in list(self._records.keys())[:overflow]:
                del self._records[old_key]

        self.save()

    def save(self) -> None:
        """이력을 임시 파일에 쓴 뒤 원자적으로 교체 저장한다."""
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.file_path.with_suffix(".tmp")
        payload = {"notified": self._records}
        with tmp_path.open("w", encoding="utf-8") as fp:
            json.dump(payload, fp, ensure_ascii=False, indent=2)
        tmp_path.replace(self.file_path)
