"""중복 알림 방지 StateStore 단위 테스트."""

from __future__ import annotations

from pathlib import Path

from src.mail_parser import ParsedEmail
from src.state_store import StateStore


def test_state_store_persistence_and_dedup(tmp_path: Path):
    state_file = tmp_path / "notified.json"
    store = StateStore(state_file)

    email_obj = ParsedEmail(
        uid="1",
        message_id="<abc@yadosys.com>",
        sender="noreply@yadosys.com",
        subject="空室お知らせ",
        date_str="Mon, 14 Dec 2026 09:00:00 +0900",
        body="空室が出ました",
    )
    key = store.build_message_key(email_obj)
    assert key == "msgid:<abc@yadosys.com>"
    assert not store.is_notified(key)

    store.mark_notified(key, {"subject": email_obj.subject})
    assert store.is_notified(key)

    reloaded = StateStore(state_file)
    assert reloaded.is_notified(key)


def test_state_store_fallback_hash_without_message_id(tmp_path: Path):
    store = StateStore(tmp_path / "notified.json")
    email_obj = ParsedEmail(
        uid="55",
        message_id="",
        sender="noreply@yadosys.com",
        subject="空室お知らせ",
        date_str="Mon, 14 Dec 2026 09:00:00 +0900",
        body="test",
    )
    key = store.build_message_key(email_obj)
    assert key.startswith("hash:")
