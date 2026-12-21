"""Select whole source files for targeted debugging without reading paths from logs."""
import posixpath
import re


def diagnostic_sources(files, output):
    if sum(map(len, files.values())) <= 24000:
        return files
    log = output.replace("\\", "/")
    selected = {}
    for path, body in files.items():
        relative = path.partition("/")[2]
        if relative and relative in log:
            selected[path] = body
    if not selected:
        return files  # Browser and integration failures often have no source location.
    for path, body in list(selected.items()):
        if path.endswith(".py"):
            # Backend tests often exercise routes, schema and persistence together.
            selected.update((k, v) for k, v in files.items() if k.endswith(".py"))
            continue
        for module in re.findall(r"""(?:from\s+|import\s*)['"](\.[^'"]+)['"]""", body):
            base = posixpath.normpath(posixpath.join(posixpath.dirname(path), module))
            for suffix in ("", ".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.tsx"):
                if base + suffix in files:
                    selected[base + suffix] = files[base + suffix]
    return selected
