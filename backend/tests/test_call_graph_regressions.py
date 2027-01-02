
from app.analysis import _build_call_graph


def make_function(
    path,
    name,
    line,
    *,
    parent_class=None,
    parent_function=None,
    call_sites=None,
    import_bindings=None,
    instance_bindings=None,
    repository_import_bindings=None,
):
    return {
        "kind": "function",
        "path": path,
        "name": name,
        "line_start": line,
        "line_end": line + 10,
        "parent_class": parent_class,
        "parent_function": parent_function,
        "call_sites": call_sites or [],
        "calls": [],
        "import_bindings": import_bindings or [],
        "instance_bindings": instance_bindings or [],
        "repository_import_bindings": (
            repository_import_bindings or {}
        ),
    }


def make_class(path, name, line):
    return {
        "kind": "class",
        "path": path,
        "name": name,
        "line_start": line,
        "line_end": line + 10,
    }


def test_local_class_constructor_is_recorded_separately():
    declarations = [
        make_function(
            "main.py",
            "create_event",
            10,
            call_sites=[
                {"name": "EventService", "line": 12},
            ],
        ),
        make_class("main.py", "EventService", 30),
    ]

    graph = _build_call_graph(declarations)

    assert len(graph["class_edges"]) == 1
    assert graph["class_edges"][0]["callee_class_name"] == "EventService"
    assert graph["class_edges"][0]["relationship_type"] == "same_file_class"
    assert graph["unresolved_calls"] == []


def test_imported_class_constructor_is_resolved():
    declarations = [
        make_function(
            "main.py",
            "create_event",
            10,
            call_sites=[
                {"name": "EventService", "line": 12},
            ],
            import_bindings=[
                {
                    "kind": "symbol",
                    "module": "services",
                    "symbol": "EventService",
                    "alias": "EventService",
                    "relative_level": 0,
                    "line": 1,
                },
            ],
        ),
        make_class("services.py", "EventService", 5),
    ]

    graph = _build_call_graph(declarations)

    assert len(graph["class_edges"]) == 1
    assert graph["class_edges"][0]["callee_path"] == "services.py"
    assert graph["class_edges"][0]["relationship_type"] == "imported_class"
    assert graph["unresolved_calls"] == []


def test_imported_class_alias_constructor_is_resolved():
    declarations = [
        make_function(
            "main.py",
            "create_event",
            10,
            call_sites=[
                {"name": "ES", "line": 12},
            ],
            import_bindings=[
                {
                    "kind": "symbol",
                    "module": "services",
                    "symbol": "EventService",
                    "alias": "ES",
                    "relative_level": 0,
                    "line": 1,
                },
            ],
        ),
        make_class("services.py", "EventService", 5),
    ]

    graph = _build_call_graph(declarations)

    assert len(graph["class_edges"]) == 1
    assert graph["class_edges"][0]["callee_class_name"] == "EventService"


def test_imported_class_method_is_resolved():
    declarations = [
        make_function(
            "main.py",
            "create_event",
            10,
            call_sites=[
                {"name": "EventService.create", "line": 15},
            ],
            import_bindings=[
                {
                    "kind": "symbol",
                    "module": "services",
                    "symbol": "EventService",
                    "alias": "EventService",
                    "relative_level": 0,
                    "line": 1,
                },
            ],
        ),
        make_class("services.py", "EventService", 5),
        make_function(
            "services.py",
            "create",
            10,
            parent_class="EventService",
        ),
    ]

    graph = _build_call_graph(declarations)

    assert len(graph["edges"]) == 1
    assert graph["edges"][0]["callee_path"] == "services.py"
    assert graph["edges"][0]["relationship_type"] == "imported_class_method"


def test_imported_module_class_method_is_resolved():
    declarations = [
        make_function(
            "main.py",
            "create_event",
            10,
            call_sites=[
                {"name": "services.EventService.create", "line": 15},
            ],
            import_bindings=[
                {
                    "kind": "module",
                    "module": "services",
                    "symbol": None,
                    "alias": "services",
                    "relative_level": 0,
                    "line": 1,
                },
            ],
        ),
        make_class("services.py", "EventService", 5),
        make_function(
            "services.py",
            "create",
            10,
            parent_class="EventService",
        ),
    ]

    graph = _build_call_graph(declarations)

    assert len(graph["edges"]) == 1
    assert graph["edges"][0]["callee_path"] == "services.py"
    assert graph["edges"][0]["relationship_type"] == "imported_class_method"


def test_module_function_does_not_match_nested_function():
    declarations = [
        make_function(
            "main.py",
            "main",
            5,
            call_sites=[
                {"name": "helper", "line": 8},
            ],
        ),
        make_function(
            "main.py",
            "helper",
            20,
            parent_function="another_function",
        ),
    ]

    graph = _build_call_graph(declarations)

    assert graph["edges"] == []
    assert len(graph["unresolved_calls"]) == 1
    assert graph["unresolved_calls"][0]["call"] == "helper"


def test_latest_preceding_instance_assignment_is_used():
    declarations = [
        make_function(
            "main.py",
            "run",
            5,
            call_sites=[
                {"name": "service.save_event", "line": 20},
            ],
            instance_bindings=[
                {
                    "variable": "service",
                    "class_expression": "FirstService",
                    "line": 10,
                },
                {
                    "variable": "service",
                    "class_expression": "SecondService",
                    "line": 15,
                },
            ],
        ),
        make_class("main.py", "FirstService", 30),
        make_class("main.py", "SecondService", 40),
        make_function(
            "main.py",
            "save_event",
            35,
            parent_class="FirstService",
        ),
        make_function(
            "main.py",
            "save_event",
            45,
            parent_class="SecondService",
        ),
    ]

    graph = _build_call_graph(declarations)

    assert len(graph["edges"]) == 1
    assert graph["edges"][0]["callee_id"].startswith(
        "main.py:45:SecondService:"
    )
    assert (
        graph["edges"][0]["relationship_type"]
        == "same_file_class_instance_method"
    )


def test_unrelated_class_method_is_not_matched_as_bare_function():
    declarations = [
        make_function(
            "main.py",
            "run",
            5,
            call_sites=[
                {"name": "save_event", "line": 8},
            ],
        ),
        make_class("main.py", "EventService", 20),
        make_function(
            "main.py",
            "save_event",
            25,
            parent_class="EventService",
        ),
    ]

    graph = _build_call_graph(declarations)

    assert graph["edges"] == []
    assert len(graph["unresolved_calls"]) == 1


def test_class_constructor_relationship_does_not_create_function_edge():
    declarations = [
        make_function(
            "main.py",
            "run",
            5,
            call_sites=[
                {"name": "EventService", "line": 8},
            ],
        ),
        make_class("main.py", "EventService", 20),
        make_function(
            "main.py",
            "__init__",
            21,
            parent_class="EventService",
        ),
    ]

    graph = _build_call_graph(declarations)

    assert len(graph["class_edges"]) == 1
    assert graph["edges"] == []
    assert graph["unresolved_calls"] == []
