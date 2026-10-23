"""The release rehearsal never migrates the source database."""
import hashlib

from agora.storage import Store
from scripts.rehearse_migration import rehearse


def test_rehearsal_preserves_source_and_original_logical_content(tmp_path):
    source = tmp_path / "source.db"
    store = Store(source)
    store.db_init()
    store.db_begin_session("retained", "private retained question")
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    result = rehearse(source)
    assert result["status"] == "passed"
    assert result["row_counts"]["sessions"] == 1
    assert result["original_columns_preserved"] and result["restored_logical_content_matches"]
    assert result["live_writes"] is False
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
    assert "private retained question" not in str(result)


def test_missing_source_is_not_created(tmp_path):
    source = tmp_path / "absent.db"
    assert rehearse(source)["status"] == "source_unavailable"
    assert not source.exists()
