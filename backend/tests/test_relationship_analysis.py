
from app.analysis import _python_declarations, _build_call_graph


def analyse_files(files):
    _, declarations = _python_declarations(files)
    return _build_call_graph(declarations)


def test_imported_function_alias_resolves_across_files():
    files = [
        {
            "path": "app/services.py",
            "content": """
def save_event():
    return True
""",
        },
        {
            "path": "app/routes.py",
            "content": """
from app.services import save_event as save

def create_event():
    save()
""",
        },
    ]

    graph = analyse_files(files)

    assert len(graph["edges"]) == 1

    edge = graph["edges"][0]

    assert edge["call"] == "save"
    assert edge["caller_path"] == "app/routes.py"
    assert edge["callee_path"] == "app/services.py"
    assert edge["relationship_type"] == "imported_symbol"
    assert edge["import_line"] == 2

    assert graph["summary"]["resolved_edges"] == 1
    assert graph["summary"]["unresolved_calls"] == 0
    assert graph["summary"]["code_executed"] is False


def test_unimported_same_name_function_is_not_assumed_to_be_connected():
    files = [
        {
            "path": "app/services.py",
            "content": """
def save_event():
    return True
""",
        },
        {
            "path": "app/routes.py",
            "content": """
def create_event():
    save_event()
""",
        },
    ]

    graph = analyse_files(files)

    # A matching function name in another file is not enough
    # to establish an import relationship.
    assert graph["edges"] == []
    assert graph["summary"]["resolved_edges"] == 0
    assert graph["summary"]["unresolved_calls"] == 1


def test_relative_import_resolves_across_files():
    files = [
        {
            "path": "app/services.py",
            "content": """
def save_event():
    return True
""",
        },
        {
            "path": "app/routes.py",
            "content": """
from .services import save_event

def create_event():
    save_event()
""",
        },
    ]

    graph = analyse_files(files)

    assert len(graph["edges"]) == 1
    assert graph["edges"][0]["callee_path"] == "app/services.py"
    assert graph["edges"][0]["relationship_type"] == "imported_symbol"


def test_module_alias_resolves_across_files():
    files = [
        {
            "path": "app/services.py",
            "content": """
def save_event():
    return True
""",
        },
        {
            "path": "app/routes.py",
            "content": """
import app.services as services

def create_event():
    services.save_event()
""",
        },
    ]

    graph = analyse_files(files)

    assert len(graph["edges"]) == 1
    assert graph["edges"][0]["callee_path"] == "app/services.py"
    assert graph["edges"][0]["call"] == "services.save_event"


def test_ambiguous_import_is_not_resolved_arbitrarily():
    files = [
        {
            "path": "app/first.py",
            "content": """
def save_event():
    return True
""",
        },
        {
            "path": "app/second.py",
            "content": """
def save_event():
    return False
""",
        },
        {
            "path": "app/routes.py",
            "content": """
def create_event():
    save_event()
""",
        },
    ]

    graph = analyse_files(files)

    assert graph["edges"] == []
    assert graph["summary"]["unresolved_calls"] == 1


def test_package_init_import_resolves():
    files = [
        {
            "path": "app/services.py",
            "content": """
def save_event():
    return True
""",
        },
        {
            "path": "app/__init__.py",
            "content": """
from .services import save_event
""",
        },
        {
            "path": "app/routes.py",
            "content": """
from app import save_event

def create_event():
    save_event()
""",
        },
    ]

    graph = analyse_files(files)

    assert len(graph["edges"]) == 1
    assert graph["edges"][0]["callee_path"] == "app/services.py"

from app.analysis import (
    _python_declarations,
    _build_call_graph,
)


def analyse_files(files):
    _, declarations = _python_declarations(files)
    return _build_call_graph(declarations)


def test_imported_class_instance_method_resolves():
    files = [
        {
            "path": "app/services.py",
            "content": """
class EventService:
    def save_event(self):
        return True
""",
        },
        {
            "path": "app/routes.py",
            "content": """
from app.services import EventService

def create_event():
    service = EventService()
    service.save_event()
""",
        },
    ]

    graph = analyse_files(files)

    matches = [
        edge for edge in graph["edges"]
        if edge["relationship_type"]
        == "imported_class_instance_method"
    ]

    assert len(matches) == 1
    assert matches[0]["callee_path"] == "app/services.py"


def test_imported_class_alias_instance_method_resolves():
    files = [
        {
            "path": "app/services.py",
            "content": """
class EventService:
    def save_event(self):
        return True
""",
        },
        {
            "path": "app/routes.py",
            "content": """
from app.services import EventService as ES

def create_event():
    service = ES()
    service.save_event()
""",
        },
    ]

    graph = analyse_files(files)

    matches = [
        edge for edge in graph["edges"]
        if edge["relationship_type"]
        == "imported_class_instance_method"
    ]

    assert len(matches) == 1


def test_imported_module_class_instance_method_resolves():
    files = [
        {
            "path": "app/services.py",
            "content": """
class EventService:
    def save_event(self):
        return True
""",
        },
        {
            "path": "app/routes.py",
            "content": """
import app.services as services

def create_event():
    service = services.EventService()
    service.save_event()
""",
        },
    ]

    graph = analyse_files(files)

    matches = [
        edge for edge in graph["edges"]
        if edge["relationship_type"]
        == "imported_class_instance_method"
    ]

    assert len(matches) == 1


def test_same_file_class_instance_method_resolves():
    files = [
        {
            "path": "app/services.py",
            "content": """
class EventService:
    def save_event(self):
        return True

def create_event():
    service = EventService()
    service.save_event()
""",
        },
    ]

    graph = analyse_files(files)

    matches = [
        edge for edge in graph["edges"]
        if edge["relationship_type"]
        == "same_file_class_instance_method"
    ]

    assert len(matches) == 1