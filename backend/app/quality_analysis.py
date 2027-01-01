
import ast
from typing import Any


# ============================================================
# CONFIGURATION
# ============================================================

MAX_FUNCTION_LINES = 30
MAX_CLASS_LINES = 200
MAX_PARAMETERS = 5
MAX_METHODS = 10

MODERATE_DECISIONS = 5
HIGH_DECISIONS = 10

MODERATE_NESTING = 2
HIGH_NESTING = 4


# ============================================================
# 1. FUNCTION COMPLEXITY ANALYSIS
# ============================================================

class FunctionComplexityVisitor(ast.NodeVisitor):
    """Measure decision points and nesting inside a function."""

    def __init__(self):
        self.decisions = 0
        self.current_nesting = 0
        self.max_nesting = 0

    def _visit_control_flow(self, node):
        self.decisions += 1
        self.current_nesting += 1

        self.max_nesting = max(
            self.max_nesting,
            self.current_nesting
        )

        self.generic_visit(node)
        self.current_nesting -= 1

    def visit_If(self, node):
        self._visit_control_flow(node)

    def visit_For(self, node):
        self._visit_control_flow(node)

    def visit_AsyncFor(self, node):
        self._visit_control_flow(node)

    def visit_While(self, node):
        self._visit_control_flow(node)

    def visit_ExceptHandler(self, node):
        self._visit_control_flow(node)

    def visit_IfExp(self, node):
        self._visit_control_flow(node)

    def visit_BoolOp(self, node):
        self.decisions += len(node.values) - 1
        self.generic_visit(node)

    def visit_Match(self, node):
        self.decisions += max(0, len(node.cases) - 1)
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        # Nested functions are analysed separately.
        return

    def visit_AsyncFunctionDef(self, node):
        return

    def visit_ClassDef(self, node):
        return


def _get_complexity_level(
    decision_points: int,
    max_nesting: int
) -> str:
    """Classify complexity using decisions and nesting."""

    if (
        decision_points > HIGH_DECISIONS
        or max_nesting > HIGH_NESTING
    ):
        return "High"

    if (
        decision_points >= MODERATE_DECISIONS
        or max_nesting > MODERATE_NESTING
    ):
        return "Moderate"

    return "Low"


def analyze_python_complexity(
    source: str
) -> dict[str, Any]:
    """Analyse Python function complexity without executing code."""

    try:
        tree = ast.parse(source)

    except SyntaxError as error:
        return {
            "status": "error",
            "message": f"Python syntax error: {error.msg}",
            "line": error.lineno,
            "total_functions": 0,
            "functions": []
        }

    functions = []

    class FunctionCollector(ast.NodeVisitor):

        def visit_FunctionDef(self, node):
            self.analyse_function(node)

        def visit_AsyncFunctionDef(self, node):
            self.analyse_function(node)

        def analyse_function(self, node):

            visitor = FunctionComplexityVisitor()

            for statement in node.body:
                visitor.visit(statement)

            complexity = 1 + visitor.decisions

            level = _get_complexity_level(
                visitor.decisions,
                visitor.max_nesting
            )

            functions.append({
                "function_name": node.name,
                "line": node.lineno,
                "complexity": complexity,
                "decision_points": visitor.decisions,
                "max_nesting": visitor.max_nesting,
                "level": level
            })

            # Analyse nested functions independently.
            for statement in node.body:
                self.visit(statement)

        def visit_ClassDef(self, node):
            for statement in node.body:
                self.visit(statement)

    collector = FunctionCollector()
    collector.visit(tree)

    return {
        "status": "success",
        "total_functions": len(functions),
        "functions": functions
    }


# ============================================================
# 2. MAINTAINABILITY ANALYSIS
# ============================================================

def _is_decorated_with(
    node,
    decorator_name: str
) -> bool:
    """Check whether a function has a specified decorator."""

    for decorator in node.decorator_list:

        if isinstance(decorator, ast.Name):
            if decorator.id == decorator_name:
                return True

        elif isinstance(decorator, ast.Attribute):
            if decorator.attr == decorator_name:
                return True

        elif isinstance(decorator, ast.Call):
            func = decorator.func

            if isinstance(func, ast.Name):
                if func.id == decorator_name:
                    return True

            elif isinstance(func, ast.Attribute):
                if func.attr == decorator_name:
                    return True

    return False


def _count_parameters(
    node,
    is_method: bool = False
) -> int:
    """Count function parameters, excluding implicit self or cls."""

    arguments = node.args

    count = (
        len(arguments.posonlyargs)
        + len(arguments.args)
        + len(arguments.kwonlyargs)
    )

    if arguments.vararg:
        count += 1

    if arguments.kwarg:
        count += 1

    # Instance and class methods have an implicit first parameter.
    # Static methods do not.
    if (
        is_method
        and not _is_decorated_with(node, "staticmethod")
    ):
        if arguments.posonlyargs:
            count -= 1

        elif arguments.args:
            count -= 1

    return count


def analyze_maintainability(
    source: str
) -> dict[str, Any]:
    """Analyse maintainability indicators without executing code."""

    try:
        tree = ast.parse(source)

    except SyntaxError as error:
        return {
            "status": "error",
            "message": f"Python syntax error: {error.msg}",
            "line": error.lineno,
            "functions_checked": 0,
            "classes_checked": 0,
            "total_findings": 0,
            "metrics": {
                "functions": [],
                "classes": []
            },
            "findings": []
        }

    findings = []
    function_metrics = []
    class_metrics = []

    functions_checked = 0
    classes_checked = 0

    class MaintainabilityVisitor(ast.NodeVisitor):

        def visit_FunctionDef(self, node):
            self._check_function(node, is_method=False)

        def visit_AsyncFunctionDef(self, node):
            self._check_function(node, is_method=False)

        def _check_function(
            self,
            node,
            is_method: bool = False
        ):
            nonlocal functions_checked

            functions_checked += 1

            end_line = getattr(
                node,
                "end_lineno",
                node.lineno
            )

            start_line = min(
                [node.lineno]
                + [
                    decorator.lineno
                    for decorator in node.decorator_list
                    if hasattr(decorator, "lineno")
                ]
            )

            function_length = end_line - start_line + 1

            parameter_count = _count_parameters(
                node,
                is_method
            )

            function_metrics.append({
                "function_name": node.name,
                "line": node.lineno,
                "function_length": function_length,
                "parameter_count": parameter_count
            })

            if function_length > MAX_FUNCTION_LINES:

                findings.append({
                    "type": "long_function",
                    "name": node.name,
                    "line": node.lineno,
                    "metric": "function_length",
                    "value": function_length,
                    "threshold": MAX_FUNCTION_LINES,
                    "severity": "medium",
                    "message": (
                        f"Function '{node.name}' contains "
                        f"{function_length} lines."
                    )
                })

            if parameter_count > MAX_PARAMETERS:

                findings.append({
                    "type": "too_many_parameters",
                    "name": node.name,
                    "line": node.lineno,
                    "metric": "parameter_count",
                    "value": parameter_count,
                    "threshold": MAX_PARAMETERS,
                    "severity": "low",
                    "message": (
                        f"Function '{node.name}' has "
                        f"{parameter_count} parameters."
                    )
                })

            # Inspect nested functions independently.
            for statement in node.body:
                self.visit(statement)

        def visit_ClassDef(self, node):
            nonlocal classes_checked

            classes_checked += 1

            end_line = getattr(
                node,
                "end_lineno",
                node.lineno
            )

            class_length = end_line - node.lineno + 1

            methods = [
                item for item in node.body
                if isinstance(
                    item,
                    (ast.FunctionDef, ast.AsyncFunctionDef)
                )
            ]

            method_count = len(methods)

            class_metrics.append({
                "class_name": node.name,
                "line": node.lineno,
                "class_length": class_length,
                "method_count": method_count
            })

            if class_length > MAX_CLASS_LINES:

                findings.append({
                    "type": "large_class",
                    "name": node.name,
                    "line": node.lineno,
                    "metric": "class_length",
                    "value": class_length,
                    "threshold": MAX_CLASS_LINES,
                    "severity": "medium",
                    "message": (
                        f"Class '{node.name}' contains "
                        f"{class_length} lines."
                    )
                })

            if method_count > MAX_METHODS:

                findings.append({
                    "type": "too_many_methods",
                    "name": node.name,
                    "line": node.lineno,
                    "metric": "method_count",
                    "value": method_count,
                    "threshold": MAX_METHODS,
                    "severity": "low",
                    "message": (
                        f"Class '{node.name}' contains "
                        f"{method_count} methods."
                    )
                })

            # Analyse class methods and nested classes.
            for statement in node.body:

                if isinstance(
                    statement,
                    (ast.FunctionDef, ast.AsyncFunctionDef)
                ):
                    self._check_function(
                        statement,
                        is_method=True
                    )

                elif isinstance(statement, ast.ClassDef):
                    self.visit(statement)

    visitor = MaintainabilityVisitor()
    visitor.visit(tree)

    return {
        "status": "success",
        "functions_checked": functions_checked,
        "classes_checked": classes_checked,
        "total_findings": len(findings),
        "metrics": {
            "functions": function_metrics,
            "classes": class_metrics
        },
        "findings": findings
    }
