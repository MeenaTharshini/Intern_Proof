
import unittest

from app.quality_analysis import (
    analyze_python_complexity,
    analyze_maintainability
)


class TestQualityEdgeCases(unittest.TestCase):

    def test_empty_source(self):
        result = analyze_python_complexity("")

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["total_functions"], 0)

    def test_invalid_syntax(self):
        result = analyze_python_complexity(
            "def broken(:"
        )

        self.assertEqual(result["status"], "error")

    def test_simple_condition(self):
        source = """
def check(value):
    if value > 10:
        return True
    return False
"""
        result = analyze_python_complexity(source)

        self.assertEqual(result["total_functions"], 1)
        self.assertEqual(result["functions"][0]["level"], "Low")

    def test_deep_nesting(self):
        source = """
def deeply_nested(a, b, c, d, e):
    if a:
        for x in range(5):
            if b:
                while c:
                    if d:
                        return e
    return False
"""
        result = analyze_python_complexity(source)

        self.assertEqual(
            result["functions"][0]["level"],
            "High"
        )

        self.assertEqual(
            result["functions"][0]["max_nesting"],
            5
        )

    def test_async_function(self):
        source = """
async def fetch_data():
    return "data"
"""
        result = analyze_python_complexity(source)

        self.assertEqual(result["total_functions"], 1)

    def test_nested_function(self):
        source = """
def outer():
    def inner():
        if True:
            return 1
        return 0
    return inner()
"""
        result = analyze_python_complexity(source)

        self.assertEqual(result["total_functions"], 2)

    def test_maintainability_empty_source(self):
        result = analyze_maintainability("")

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["total_findings"], 0)

    def test_too_many_parameters(self):
        source = """
def calculate(a, b, c, d, e, f):
    return a + b + c + d + e + f
"""
        result = analyze_maintainability(source)

        self.assertTrue(
            any(
                finding["type"] == "too_many_parameters"
                for finding in result["findings"]
            )
        )

    def test_static_method_parameters(self):
        source = """
class Calculator:
    @staticmethod
    def add(a, b, c, d, e, f):
        return a + b + c + d + e + f
"""
        result = analyze_maintainability(source)

        self.assertTrue(
            any(
                finding["type"] == "too_many_parameters"
                for finding in result["findings"]
            )
        )


if __name__ == "__main__":
    unittest.main()
