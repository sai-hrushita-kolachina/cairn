"""Citation critic: deterministic check that every [[path:start-end]] citation is real and was inspected."""
import re

CITE_RX = re.compile(r"\[\[\s*([^\[\]:]+?)\s*:\s*(\d+)(?:\s*-\s*(\d+))?\s*\]\]")


def resolve_path(index, path: str):
    path = path.strip().lstrip("./").replace("\\", "/")
    if path in index.files:
        return path
    matches = [p for p in index.files if p.endswith("/" + path)]
    return matches[0] if len(matches) == 1 else None


def verify_citations(index, text: str, evidence: dict) -> list:
    """evidence: path -> [(start, end)] ranges the agent actually saw via tools."""
    results, seen = [], set()
    for m in CITE_RX.finditer(text):
        raw = m.group(0)
        if raw in seen:
            continue
        seen.add(raw)
        start = int(m.group(2))
        end = int(m.group(3) or start)
        item = {"raw": raw, "path": m.group(1).strip(), "start": start, "end": end}
        path = resolve_path(index, m.group(1))
        if path is None:
            item.update(status="invalid", message=f"{m.group(1)} does not exist in the repository.")
        else:
            item["path"] = path
            total = len(index.files[path])
            if start < 1 or end < start or end > total:
                item.update(status="invalid", message=f"{path} has {total} lines; {start}-{end} is out of range.")
            elif not any(a <= end and start <= b for a, b in evidence.get(path, [])):
                item.update(status="uninspected", message=f"{path}:{start}-{end} was cited but never opened or returned by a tool.")
            else:
                item["status"] = "verified"
        results.append(item)
    return results


def issues(citations: list) -> list:
    return [c["message"] for c in citations if c["status"] != "verified"]
