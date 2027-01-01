import unittest

from app.main import analyze_repository_quality


class TestRepositoryQuality(unittest.TestCase):

    def test_python_file_is_analyzed(self):
        snapshot = {
            "files": [
                {
                    "path": "app/example.py",
                    "content": """
def calculate(a, b):
    if a > b:
        return a
    return b
"""
                }
            ]
        }

        result = analyze_repository_quality(snapshot)

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["scanned_python_files"], 1)
        self.assertEqual(len(result["files"]), 1)

    def test_non_python_files_are_ignored(self):
        snapshot = {
            "files": [
                {"path": "README.md", "content": "# Project"},
                {"path": "app.js", "content": "console.log('Hello')"}
            ]
        }

        result = analyze_repository_quality(snapshot)

        self.assertEqual(result["scanned_python_files"], 0)
        self.assertEqual(len(result["files"]), 0)

    def test_empty_repository(self):
        result = analyze_repository_quality({"files": []})

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["scanned_python_files"], 0)
        self.assertEqual(result["files"], [])

    def test_invalid_python_syntax_does_not_crash(self):
        snapshot = {
            "files": [
                {
                    "path": "broken.py",
                    "content": "def broken(:"
                }
            ]
        }

        result = analyze_repository_quality(snapshot)

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["scanned_python_files"], 1)
        self.assertEqual(
            result["files"][0]["complexity"]["status"],
            "error"
        )


if __name__ == "__main__":
    unittest.main()