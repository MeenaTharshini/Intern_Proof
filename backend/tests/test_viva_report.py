from app.reports import build_report
from app.viva import pick

def test_picks_python_and_javascript_functions():
    py = "def total(items):\n" + "    x = 1\n" * 6 + "    return x\n"
    js = "export function add(a, b) {\n" + "  a += 1;\n" * 6 + "  return a + b;\n}\n"
    assert pick([{"path": "a.py", "content": py}])["name"] == "total"
    assert pick([{"path": "a.ts", "content": js}])["name"] == "add"
    assert pick([{"path": "a.md", "content": py}]) is None

def test_report_with_viva_and_long_answer():
    submission = {
        "viva": {"path": "a.py", "line": 1, "name": "f", "code": "def f():\n  pass", "question": "Why?", "rating": 3, "note": "Explained it well"},
        "student_answers": [{"question_id": "q", "question": "How?", "answer": "word " * 1000}],
        "assessment": {"answer_reviews": {}, "rubric": {}, "recommendation": "Meets expectations",
                       "conclusion": "Good work overall.", "finalized_by": "E", "finalized_at": "2026-12-31"},
    }
    assert build_report(submission, {"evidence": []}).startswith(b"%PDF")
