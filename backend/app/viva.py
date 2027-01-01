"""Pick one real function from the student's repository for a live check."""
import ast, random, re

QUESTIONS = [
    "Explain what this code does, line by line, and why it is needed.",
    "What input would make this code fail or behave wrongly? Show how you would fix it.",
    "Make one small change to this code that the evaluator asks for, and explain its effect.",
]
JS = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function\s+(\w+)|const\s+(\w+)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>\s*\{)")

def functions(files):
    found = []
    for f in files:
        path, text = f.get("path", ""), f.get("content") or ""
        lines, low = text.split("\n"), path.lower()
        if "test" in low or "node_modules" in low:
            continue
        spans = []
        if low.endswith(".py"):
            try:
                spans = [(n.name, n.lineno - 1, n.end_lineno) for n in ast.walk(ast.parse(text))
                         if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            except (SyntaxError, ValueError):
                continue
        elif low.endswith((".js", ".jsx", ".ts", ".tsx")):
            for start, line in enumerate(lines):
                match = JS.match(line)
                if match:
                    # ends at the first closing brace with the same indentation
                    indent = line[:len(line) - len(line.lstrip())]
                    end = next((i + 1 for i in range(start + 1, len(lines)) if lines[i].startswith(indent + "}")), None)
                    if end:
                        spans.append((match[1] or match[2], start, end))
        found += [{"path": path, "name": name, "line": a + 1, "code": "\n".join(lines[a:b])}
                  for name, a, b in spans if 6 <= b - a <= 40]
    return found

def pick(files):
    found = functions(files)
    return {**random.choice(found), "question": random.choice(QUESTIONS)} if found else None
