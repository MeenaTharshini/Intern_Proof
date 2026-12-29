import asyncio

import pytest

from app.analysis import analyse, ai_assess, parse_repo
from app.config import settings


def test_repo_parser():
    assert parse_repo("https://github.com/example/demo") == ("example", "demo")


@pytest.mark.parametrize("url", [
    "", "not-a-url", "https://gitlab.com/example/demo",
    "https://github.com/", "https://github.com/example",
    "https://user:password@github.com/example/demo",
    "https://github.com/example/%2Fdemo",
])
def test_repo_parser_rejects_invalid_urls(url):
    with pytest.raises(ValueError):
        parse_repo(url)


def test_repo_parser_rejects_malformed_port():
    with pytest.raises(ValueError):
        parse_repo("https://github.com:invalid/example/demo")


def _complete_inspection():
    return {
        "tree_complete": True,
        "retrieval_complete": True,
        "selection_complete": True,
        "warnings": [],
    }


def test_static_analysis_reports_evidence_and_commit():
    snapshot = {
        "repo": "demo",
        "commit_sha": "a" * 40,
        "files": [
            {"path": "main.py", "content": "from fastapi import FastAPI\napp = FastAPI()\n\n@app.get('/health')\ndef hello():\n    return {'ok': True}"},
            {"path": "tests/test_main.py", "content": "def test_hello():\n    assert True"},
            {"path": "README.md", "content": "# Demo\nProject documentation."},
            {"path": "requirements.txt", "content": "fastapi"},
        ],
        "inspection": _complete_inspection(),
    }
    result = analyse(snapshot)

    assert result["summary"]["python_functions"] == 2
    assert result["summary"]["inspection_complete"] is True
    assert result["summary"]["commit_sha"] == "a" * 40
    assert result["summary"]["api_indicators"] >= 1

    test_evidence = next(x for x in result["evidence"] if x["criterion_id"] == "TEST-01")
    assert test_evidence["status"] == "Supported"
    assert test_evidence["sources"][0]["path"] == "tests/test_main.py"


def test_python_evidence_has_traceable_line_numbers():
    snapshot = {"files": [{
        "path": "src/service.py",
        "content": "import os\n\ndef create_user(name):\n    return {'name': name}\n",
    }]}
    result = analyse(snapshot)
    implementation = next(x for x in result["evidence"] if x["criterion_id"] == "CODE-01")
    source = implementation["sources"][0]
    assert source["path"] == "src/service.py"
    assert source["line_start"] == 3
    assert source["line_end"] == 4
    assert "def create_user" in source["excerpt"]


def test_obvious_secret_pattern_is_flagged_as_conflicting():
    result = analyse({"files": [{
        "path": "settings.py",
        "content": 'api_key = "THIS_IS_A_FAKE_TEST_KEY_12345"',
    }]})
    security = next(x for x in result["evidence"] if x["criterion_id"] == "SEC-01")
    assert security["status"] == "Conflicting"
    assert security["sources"][0]["path"] == "settings.py"
    assert security["sources"][0]["line_start"] == 1


def test_empty_snapshot_returns_cautious_result():
    result = analyse({"files": []})
    assert result["summary"]["files_inspected"] == 0
    assert result["summary"]["python_functions"] == 0
    assert result["summary"]["python_classes"] == 0
    assert result["summary"]["inspection_complete"] is False
    assert len(result["evidence"]) >= 10
    assert len(result["questions"]) >= 2


def test_inspection_warnings_mark_analysis_incomplete():
    result = analyse({
        "files": [{"path": "main.py", "content": "def hello():\n    return 'hi'"}],
        "inspection": {**_complete_inspection(), "warnings": ["Some files could not be retrieved."]},
    })
    assert result["summary"]["inspection_complete"] is False


def test_incomplete_tree_marks_analysis_incomplete():
    result = analyse({
        "files": [{"path": "main.py", "content": "def hello():\n    return 'hi'"}],
        "inspection": {**_complete_inspection(), "tree_complete": False},
    })
    assert result["summary"]["inspection_complete"] is False


def test_feature_signals_are_line_traceable_and_cautious():
    snapshot = {
        "files": [
            {"path": "api.py", "content": "from fastapi import FastAPI\napp = FastAPI()\n@app.post('/users')\ndef create_user():\n    pass"},
            {"path": "db.py", "content": "from pymongo import MongoClient\nclient = MongoClient()"},
            {"path": "auth.py", "content": "from passlib.hash import bcrypt\n"},
            {"path": "schema.py", "content": "from pydantic import BaseModel\nclass User(BaseModel):\n    name: str"},
        ],
        "inspection": _complete_inspection(),
    }
    result = analyse(snapshot)
    by_id = {item["criterion_id"]: item for item in result["evidence"]}
    for criterion in ("API-01", "DATA-01", "AUTH-01", "VAL-01"):
        assert by_id[criterion]["status"] == "Supported"
        assert by_id[criterion]["sources"]
        assert by_id[criterion]["sources"][0]["line_start"] is not None
    assert "not prove" in by_id["API-01"]["explanation"]


def test_documentation_claims_are_marked_as_candidates_not_verified():
    result = analyse({"files": []}, documentation="We provide JWT authentication and database storage.")
    item = next(x for x in result["evidence"] if x["criterion_id"] == "DOC-CODE-01")
    assert item["status"] == "Partially supported"
    assert item["sources"][0]["path"] == "submitted_documentation"


def test_ai_assessment_is_disabled_without_api_key(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "")
    result = asyncio.run(ai_assess(
        snapshot={"repo": "example/demo", "files": []},
        evidence=[], documentation="", responsibilities="",
    ))
    assert result["enabled"] is False
    assert result["status"] == "not_configured"
