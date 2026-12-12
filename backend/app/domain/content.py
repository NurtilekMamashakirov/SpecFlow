from difflib import SequenceMatcher
import re


def diff(before: str, after: str):
    # Keep line endings in matching so a final newline is a real change.
    old, new = before.splitlines(True), after.splitlines(True)
    rows = []
    for tag, i, end_i, j, end_j in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == "equal":
            for offset in range(end_i - i):
                rows.append(("equal", i + offset + 1, j + offset + 1, old[i + offset]))
        if tag in ("delete", "replace"):
            rows.extend(("delete", pos + 1, None, old[pos]) for pos in range(i, end_i))
        if tag in ("insert", "replace"):
            rows.extend(("add", None, pos + 1, new[pos]) for pos in range(j, end_j))
    return {"added": sum(r[0] == "add" for r in rows), "removed": sum(r[0] == "delete" for r in rows),
            "lines": [dict(kind=k, old=o, new=n, text=t.rstrip("\r\n")) for k, o, n, t in rows]}


def sections(markdown):
    aliases = {"требования": "requirements", "requirements": "requirements",
               "ограничения": "constraints", "constraints": "constraints",
               "критерии приёмки": "acceptance_criteria", "критерии приемки": "acceptance_criteria",
               "acceptance criteria": "acceptance_criteria"}
    result = {key: [] for key in aliases.values()}
    current = None
    fence = None
    for line in markdown.splitlines():
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token.startswith(fence):
                fence = None
            continue
        heading = re.match(r"^#{1,2}\s+(.+)$", line)
        if heading and not fence:
            current = aliases.get(heading[1].strip().casefold())
        elif current and line.strip():
            result[current].append(re.sub(r"^[-*+]\s+", "", line.strip()))
    return result
