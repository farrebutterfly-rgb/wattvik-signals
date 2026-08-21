import json
import sqlite3
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from krets.sync.lovable_push import SYNC_STATE_PATH, run_sync


def _sqlite_conn():
    c = sqlite3.connect(":memory:")
    c.execute("""
        CREATE TABLE public_signal (
            sig_date TEXT,
            source TEXT,
            kind TEXT,
            mpn_hint TEXT,
            category_hint TEXT,
            title TEXT,
            url TEXT,
            PRIMARY KEY (sig_date, source, url)
        )
    """)
    return c


def _insert_rows(conn, n: int):
    for i in range(n):
        conn.execute(
            "INSERT INTO public_signal VALUES (?, 'src', 'pcn', ?, NULL, ?, ?)",
            (f"2026-08-{21 + i // 5:02d}", f"MPN-{i}", f"Title {i}", f"http://x/{i}"),
        )


@patch("krets.sync.lovable_push.get_conn")
@patch("krets.sync.lovable_push.requests.post")
@patch.dict("os.environ", {"KRETS_LOVABLE_INGEST_URL": "http://test/ingest", "KRETS_INGEST_KEY": "secret"}, clear=False)
def test_sync_skipped_without_env(_mock_post, _mock_conn):
    # Clear env specifically for this test
    with patch.dict("os.environ", {}, clear=True):
        result = run_sync()
        assert result["status"] == "skipped"


@patch("krets.sync.lovable_push.get_conn")
@patch("krets.sync.lovable_push.requests.post")
@patch.dict("os.environ", {"KRETS_LOVABLE_INGEST_URL": "http://test/ingest", "KRETS_INGEST_KEY": "secret"}, clear=False)
def test_sync_batches_and_watermark(mock_post, mock_conn, tmp_path, monkeypatch):
    monkeypatch.setattr("krets.sync.lovable_push.SYNC_STATE_PATH", tmp_path / "sync_state.json")
    conn = _sqlite_conn()
    _insert_rows(conn, 250)
    mock_conn.return_value = conn

    mock_post.return_value = MagicMock(raise_for_status=MagicMock(), json=MagicMock(return_value={"received": 200, "inserted": 200}))

    result = run_sync()
    assert result["status"] == "ok"
    assert result["rows"] == 250
    assert result["batches"] == 2
    assert mock_post.call_count == 2
    # Watermark updated
    state = json.loads((tmp_path / "sync_state.json").read_text())
    assert state["last_count"] == 250


@patch("krets.sync.lovable_push.get_conn")
@patch("krets.sync.lovable_push.requests.post")
@patch.dict("os.environ", {"KRETS_LOVABLE_INGEST_URL": "http://test/ingest", "KRETS_INGEST_KEY": "secret"}, clear=False)
def test_sync_retry_then_fail(mock_post, mock_conn, tmp_path, monkeypatch):
    monkeypatch.setattr("krets.sync.lovable_push.SYNC_STATE_PATH", tmp_path / "sync_state.json")
    conn = _sqlite_conn()
    _insert_rows(conn, 10)
    mock_conn.return_value = conn

    mock_post.side_effect = Exception("timeout")
    result = run_sync()
    assert result["status"] == "failed"
    assert mock_post.call_count == 3
    # Watermark NOT updated
    assert not (tmp_path / "sync_state.json").exists()


@patch("krets.sync.lovable_push.get_conn")
@patch("krets.sync.lovable_push.requests.post")
@patch.dict("os.environ", {"KRETS_LOVABLE_INGEST_URL": "http://test/ingest", "KRETS_INGEST_KEY": "secret"}, clear=False)
def test_sync_respects_watermark(mock_post, mock_conn, tmp_path, monkeypatch):
    state_path = tmp_path / "sync_state.json"
    state_path.write_text(json.dumps({"last_sig_date": "2026-08-21", "last_count": 5}))
    monkeypatch.setattr("krets.sync.lovable_push.SYNC_STATE_PATH", state_path)
    conn = _sqlite_conn()
    conn.execute("INSERT INTO public_signal VALUES ('2026-08-20','old','pcn','OLD',NULL,'Old','http://old')")
    conn.execute("INSERT INTO public_signal VALUES ('2026-08-22','new','pcn','NEW',NULL,'New','http://new')")
    mock_conn.return_value = conn

    mock_post.return_value = MagicMock(raise_for_status=MagicMock(), json=MagicMock(return_value={"received": 1, "inserted": 1}))

    result = run_sync()
    assert result["rows"] == 1
    sent = mock_post.call_args.kwargs["json"]
    assert len(sent) == 1
    assert sent[0]["sig_date"] == "2026-08-22"
