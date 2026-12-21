"""Inventory first-party runtime functions without importing application modules.

Run from the repository root with Python 3.11 and frontend dependencies installed.
This is a static triage tool. Branch counts are not execution coverage.
"""
import ast
import csv
import json
import subprocess
from pathlib import Path


class Functions(ast.NodeVisitor):
    def __init__(self, filename, rows):
        self.path = filename.as_posix()
        self.rows = rows
        self.names = []

    def visit_ClassDef(self, node):
        self.names.append(node.name)
        self.generic_visit(node)
        self.names.pop()

    def visit_FunctionDef(self, node):
        self.names.append(node.name)
        children = list(ast.walk(node))
        branches = sum(isinstance(n, (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While,
                                      ast.ExceptHandler, ast.match_case, ast.BoolOp)) for n in children)
        notes = []
        if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and n.func.attr == "all" for n in children):
            notes.append("review result bounds")
        if any(isinstance(n, ast.ExceptHandler) and n.body and isinstance(n.body[0], ast.Pass)
               for n in children):
            notes.append("review ignored exception")
        routes = [ast.unparse(d) for d in node.decorator_list if isinstance(d, ast.Call)
                  and ast.unparse(d.func).startswith(("router.", "app."))]
        self.rows.append([self.path, ".".join(self.names), node.lineno, node.end_lineno-node.lineno+1,
                          branches, ", ".join(notes), " | ".join(routes)])
        self.generic_visit(node)
        self.names.pop()

    visit_AsyncFunctionDef = visit_FunctionDef


def inventory():
    rows = []
    for root in ("backend/app", "docker", "scripts"):
        for path in sorted(Path(root).rglob("*.py")):
            Functions(path, rows).visit(ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path)))
    js = subprocess.run(["node", "scripts/audit_functions.cjs"], capture_output=True,
                        encoding="utf8", check=True)
    rows.extend(json.loads(js.stdout))
    output = Path("docs/function-inventory.csv")
    with output.open("w", newline="", encoding="utf8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["file", "function", "line", "lines", "branch_sites", "review_hints", "route_decorators"])
        writer.writerows(rows)
    for prefix in ("backend/", "frontend/", "docker/", "scripts/"):
        subset = [r for r in rows if r[0].startswith(prefix)]
        print(prefix, len(subset), "functions", len({r[0] for r in subset}), "files")
    print("Highest branch counts (including nested blocks)")
    for row in sorted(rows, key=lambda row: -row[4])[:12]:
        print(*row[:5])


if __name__ == "__main__":
    inventory()
