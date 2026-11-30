import base64
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.analyzers import isolated
from app.analyzers.models import AnalyzerStatus
from app.core.config import Settings
from app.workers import tasks
from app.workers.finalize_transport import (
    FINALIZE_TASK,
    MAX_FINALIZE_MESSAGE_BYTES,
    FinalizeChannel,
    trusted_finalize,
)


def result() -> dict[str, object]:
    return {
        "name": "bandit",
        "status": "ok",
        "findings": [],
        "duration_ms": 0,
        "dropped": 0,
        "artifacts": {},
    }


@pytest.mark.parametrize("problem", ["oversized", "broken", "job_id", "extra", "schema_version"])
def test_invalid_result_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, problem: str) -> None:
    job_id = uuid4()
    settings = Settings(results_root=tmp_path)
    path = isolated.result_path(settings, job_id)
    path.parent.mkdir()
    bandit = result()
    if problem == "extra":
        bandit["unknown"] = True
    payload = {
        "schema_version": 1 if problem == "schema_version" else 2,
        "job_id": str(uuid4() if problem == "job_id" else job_id),
        "results": {"bandit": bandit},
    }
    path.write_text("{" if problem == "broken" else json.dumps(payload), encoding="utf-8")
    if problem == "oversized":
        monkeypatch.setattr(isolated, "MAX_RESULT_BYTES", 8)
    assert isolated.read_results(settings, job_id)[0].status == AnalyzerStatus.FAILED


def test_worker_redacts_and_rebuilds_finding(tmp_path: Path) -> None:
    job_id = uuid4()
    settings = Settings(results_root=tmp_path)
    bandit = result()
    bandit["findings"] = [
        {
            "tool": "bandit",
            "category": "security",
            "severity": "high",
            "confidence": "high",
            "rule_id": "B001",
            "title": "Fixture",
            "description": "",
            "file_path": "fixture.py",
            "evidence": "password = 'synthetic-value'",
        }
    ]
    path = isolated.result_path(settings, job_id)
    path.parent.mkdir()
    path.write_text(
        json.dumps({"schema_version": 2, "job_id": str(job_id), "results": {"bandit": bandit}}),
        encoding="utf-8",
    )
    finding = isolated.read_results(settings, job_id)[0].findings[0]
    assert finding.evidence == "password = '[REDACTED]'"
    assert len(finding.fingerprint) == 64


def test_production_requires_isolated_mode() -> None:
    with pytest.raises(ValidationError, match="requires isolated analyzers"):
        Settings(environment="production", analyzer_mode="local")


def test_ingest_continues_to_analyzer(monkeypatch: pytest.MonkeyPatch) -> None:
    job_id = str(uuid4())
    ingest = Mock(return_value=True)
    broker = MagicMock()
    send = broker.__enter__.return_value.lpush
    monkeypatch.setattr(tasks, "get_settings", lambda: Settings(analyzer_mode="isolated"))
    monkeypatch.setattr(tasks, "get_sessionmaker", Mock())
    monkeypatch.setattr(tasks.scan_runner, "ingest_isolated", ingest)
    monkeypatch.setattr(tasks.Redis, "from_url", Mock(return_value=broker))
    tasks.run_scan_task.run(job_id)
    send.assert_called_once_with("launch", job_id)
    ingest.return_value = False
    send.reset_mock()
    tasks.run_scan_task.run(job_id)
    send.assert_not_called()


def test_finalize_envelope_replaces_untrusted_delivery_metadata() -> None:
    body = [[str(uuid4())], {}, {"callbacks": None}]
    message = {
        "headers": {"task": FINALIZE_TASK, "timelimit": [999999, 999999]},
        "content-type": "application/json",
        "body": base64.b64encode(json.dumps(body).encode()).decode(),
        "properties": {"delivery_info": {"exchange": "", "routing_key": "celery"}},
    }
    canonical = trusted_finalize(message)
    assert canonical is not None
    assert canonical["properties"]["delivery_info"] == {"exchange": "", "routing_key": "finalize"}
    assert "timelimit" not in canonical["headers"]
    message["headers"] = {"task": "scans.run"}
    assert trusted_finalize(message) is None
    body[2] = {"callbacks": [{"task": "scans.run"}]}
    message["headers"] = {"task": FINALIZE_TASK}
    message["body"] = base64.b64encode(json.dumps(body).encode()).decode()
    assert trusted_finalize(message) is None


@pytest.mark.parametrize("raw", [b"broken", b"x" * (MAX_FINALIZE_MESSAGE_BYTES + 1)])
def test_invalid_finalize_wire_message_never_reaches_delivery(raw: bytes) -> None:
    client = Mock()
    client.parse_response.return_value = (b"finalize", raw)
    channel = SimpleNamespace(
        client=client,
        connection_errors=(ConnectionError,),
        sep="\x06\x16",
        connection=Mock(),
        _queue_cycle=Mock(),
        _in_poll=True,
        _flush_brpop_reauth=Mock(),
    )
    assert FinalizeChannel._brpop_read(channel)
    channel.connection._deliver.assert_not_called()
    channel._flush_brpop_reauth.assert_called_once()
