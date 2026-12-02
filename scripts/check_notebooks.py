#!/usr/bin/env python3
"""Smoke-check the tutorial notebooks without executing them.

Catches the failure classes that full execution would, minus the cost
(no LLM/API calls, no kernel):
1. Every notebook parses as valid JSON.
2. Every code cell's source compiles (IPython magic lines skipped).
3. Every third-party import used in the notebooks is importable, including
   names imported with `from` and dotted submodule paths (e.g. `langgraph.checkpoint.sqlite`,
   which requires the separate `langgraph-checkpoint-sqlite` distribution).
   Guards against a notebook using a dependency that isn't declared/installed
   (e.g. the rank_bm25 gap in 10.rag).
"""

import ast
import importlib
import json
import pathlib
import sys
import warnings

ROOT = pathlib.Path(__file__).resolve().parent.parent
errors = []


def py_lines(src: str) -> list[str]:
    """Drop IPython magic lines (!pip / %env …) which are not valid Python."""
    return [line for line in src.splitlines() if not line.lstrip().startswith(("!", "%"))]


def collect_imports(src: str) -> set[tuple[str, str | None]]:
    """Collect every imported module path, keeping dotted submodules intact."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return set()
    imports: set[tuple[str, str | None]] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add((alias.name, None))
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            imports.update((node.module, alias.name) for alias in node.names)
    return imports


notebooks = sorted(ROOT.glob("*.ipynb"))
if not notebooks:
    print("No notebooks found at repo root")
    sys.exit(1)

# 1 & 2: JSON validity + cells compile
for nb in notebooks:
    try:
        data = json.loads(nb.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - report any JSON failure
        errors.append(f"{nb.name}: invalid JSON — {exc}")
        continue
    for i, cell in enumerate(data.get("cells", [])):
        if cell.get("cell_type") != "code":
            continue
        code = "\n".join(py_lines("".join(cell.get("source", []))))
        if not code.strip():
            continue
        try:
            # PyCF_ALLOW_TOP_LEVEL_AWAIT: Jupyter kernels run cells async,
            # so top-level `await` is valid there but not in plain compile().
            compile(code, f"{nb.name}:cell{i}", "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        except SyntaxError as exc:
            errors.append(f"{nb.name}:cell{i}: syntax error — {exc}")

# 3: Validate modules and explicitly imported names using Python import semantics.
stdlib = set(sys.stdlib_module_names)
imports: dict[tuple[str, str | None], str] = {}
for nb in notebooks:
    try:
        data = json.loads(nb.read_text(encoding="utf-8"))
    except Exception:
        continue  # already reported in step 1
    for i, cell in enumerate(data.get("cells", [])):
        if cell.get("cell_type") != "code":
            continue
        src = "\n".join(py_lines("".join(cell.get("source", []))))
        for module, name in collect_imports(src):
            if module.split(".")[0] not in stdlib:
                imports.setdefault((module, name), f"{nb.name}:cell{i}")

for (module, name), location in sorted(
    imports.items(), key=lambda item: (item[0][0], item[0][1] or "")
):
    statement = f"from {module} import {name}" if name else f"import {module}"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if name is None:
                importlib.import_module(module)
            else:
                imported = __import__(module, fromlist=[name])
                if name != "*":
                    getattr(imported, name)
    except Exception as exc:
        errors.append(f"{location}: {statement} — {type(exc).__name__}: {exc}")

if errors:
    print("\n".join(errors))
    sys.exit(1)
print(
    f"OK: {len(notebooks)} notebooks valid, all cells compile, "
    f"{len(imports)} third-party imports available"
)
