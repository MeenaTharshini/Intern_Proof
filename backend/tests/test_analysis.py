
import asyncio

import pytest

from app.analysis import analyse, ai_assess, parse_repo
from app.config import settings


def test_repo_parser():
    assert parse_repo(
        "https://github.com/example/demo"
    ) == ("example", "demo")


@pytest.mark.parametrize(
    "url",
    [
        "",
        "not-a-url",
        "https://gitlab.com/example/demo",
        "https://github.com/",
        "https://github.com/example",
        "https://user:password@github.com/example/demo",
        "https://github.com/example/%2Fdemo",
    ],
)
def test_repo_parser_rejects_invalid_urls(url):
    with pytest.raises(ValueError):
        parse_repo(url)


def test_repo_parser_rejects_malformed_port():
    with pytest.raises(ValueError):
        parse_repo("https://github.com:invalid/example/demo")


def test_static_analysis_reports_evidence():
    snapshot = {
        "repo": "demo",
        "commit_sha": "a" * 40,
        "files": [
            {
                "path": "main.py",
                "content": "def hello():\n    return 'hi'",
            },
            {
                "path": "tests/test_main.py",
                "content": "def test_hello():\n    assert True",
            },
            {
                "path": "README.md",
                "content": "# Demo\nProject documentation.",
            },
            {
                "path": "requirements.txt",
                "content": "fastapi",
            },
        ],
        "inspection": {
            "tree_complete": True,
            "retrieval_complete": True,
            "selection_complete": True,
            "warnings": [],
        },
    }

    result = analyse(snapshot)

    assert result["summary"]["python_functions"] == 2
    assert result["summary"]["inspection_complete"] is True
    assert result["summary"]["commit_sha"] == "a" * 40

    test_evidence = next(
        item
        for item in result["evidence"]
        if item["criterion_id"] == "TEST-01"
    )

    assert test_evidence["status"] == "Present"
    assert test_evidence["sources"]
    assert test_evidence["sources"][0]["path"] == "tests/test_main.py"


def test_python_evidence_has_traceable_line_numbers():
    snapshot = {
        "files": [
            {
                "path": "src/service.py",
                "content": (
                    "import os\n"
                    "\n"
                    "def create_user(name):\n"
                    "    return {'name': name}\n"
                ),
            }
        ]
    }

    result = analyse(snapshot)

    implementation = next(
        item
        for item in result["evidence"]
        if item["criterion_id"] == "CODE-01"
    )

    source = implementation["sources"][0]

    assert source["path"] == "src/service.py"
    assert source["line_start"] == 3
    assert source["line_end"] == 4
    assert "def create_user" in source["excerpt"]


def test_obvious_secret_pattern_is_flagged():
    snapshot = {
        "files": [
            {
                "path": "settings.py",
                "content": 'api_key = "THIS_IS_A_FAKE_TEST_KEY_12345"',
            }
        ]
    }

    result = analyse(snapshot)

    security_evidence = next(
        item
        for item in result["evidence"]
        if item["criterion_id"] == "SEC-01"
    )

    assert security_evidence["status"] == "Potential patterns detected"
    assert security_evidence["sources"]
    assert security_evidence["sources"][0]["path"] == "settings.py"
    assert security_evidence["sources"][0]["line_start"] == 1


def test_empty_snapshot_returns_cautious_result():
    result = analyse({"files": []})

    assert result["summary"]["files_inspected"] == 0
    assert result["summary"]["python_functions"] == 0
    assert result["summary"]["python_classes"] == 0
    assert result["summary"]["inspection_complete"] is False
    assert len(result["evidence"]) == 6
    assert len(result["questions"]) == 3


def test_inspection_warnings_mark_analysis_incomplete():
    snapshot = {
        "files": [
            {
                "path": "main.py",
                "content": "def hello():\n    return 'hi'",
            }
        ],
        "inspection": {
            "tree_complete": True,
            "warnings": ["Some files could not be retrieved."],
        },
    }

    result = analyse(snapshot)

    assert result["summary"]["inspection_complete"] is False
    assert result["summary"]["inspection_warnings"] == [
        "Some files could not be retrieved."
    ]


def test_incomplete_tree_marks_analysis_incomplete():
    snapshot = {
        "files": [
            {
                "path": "main.py",
                "content": "def hello():\n    return 'hi'",
            }
        ],
        "inspection": {
            "tree_complete": False,
            "warnings": [],
        },
    }

    result = analyse(snapshot)

    assert result["summary"]["inspection_complete"] is False


def test_ai_assessment_is_disabled_without_api_key(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "")

    result = asyncio.run(
        ai_assess(
            snapshot={"repo": "example/demo", "files": []},
            evidence=[],
            documentation="",
            responsibilities="",
        )
    )

    assert result["enabled"] is False
    assert result["status"] == "not_configured"
