import argparse
import json
import re
import sys
from datetime import datetime, timezone


def parse_iso(ts: str):
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        return None


def fmt_local(dt, tz_offset_hours: float = -3.0):
    if dt is None:
        return "-"
    from datetime import timedelta
    local_dt = dt.astimezone(timezone(timedelta(hours=tz_offset_hours)))
    return local_dt.strftime("%H:%M:%S.%f")[:-3]


def extract_spans(text: str) -> list[dict]:
    spans = []
    for m in re.finditer(r"\{[\s\S]*?\n\}", text):
        raw = m.group(0)
        if '"name"' not in raw or '"context"' not in raw:
            continue
        try:
            obj = json.loads(raw)
        except Exception:
            continue
        if not isinstance(obj, dict) or "name" not in obj or "context" not in obj:
            continue

        st_raw = obj.get("start_time", "")
        et_raw = obj.get("end_time", "")
        t1 = parse_iso(st_raw)
        t2 = parse_iso(et_raw)
        dur_ms = round((t2 - t1).total_seconds() * 1000, 2) if (t1 and t2) else None

        ctx = obj["context"]
        spans.append(
            {
                "name": obj.get("name"),
                "trace_id": ctx.get("trace_id", ""),
                "span_id": ctx.get("span_id", ""),
                "parent_id": obj.get("parent_id"),
                "start_time": st_raw,
                "end_time": et_raw,
                "t1": t1,
                "dur_ms": dur_ms,
                "attrs": obj.get("attributes", {}) or {},
            }
        )
    return spans


def short_id(val: str | None, n: int = 8) -> str:
    if not val:
        return "-"
    s = val.removeprefix("0x")
    return s[:n]


def status_badge(attrs: dict) -> str:
    if "mcp.tool.ok" in attrs:
        return "OK" if attrs["mcp.tool.ok"] else "FAIL"
    if "http.response.status_code" in attrs:
        return str(attrs["http.response.status_code"])
    return "-"


def print_table(spans: list[dict], tz_offset: float) -> None:
    headers = ("TIME_LOC", "TRACE", "SPAN", "PARENT", "DUR_MS", "ST", "NAME")
    spans_sorted = sorted(spans, key=lambda x: x["t1"] or datetime.min.replace(tzinfo=timezone.utc))
    rows = []
    for s in spans_sorted:
        rows.append(
            (
                fmt_local(s["t1"], tz_offset),
                short_id(s["trace_id"], 8),
                short_id(s["span_id"], 6),
                short_id(s["parent_id"], 6),
                f"{s['dur_ms']:.2f}" if s["dur_ms"] is not None else "-",
                status_badge(s["attrs"]),
                s["name"] or "",
            )
        )

    widths = [len(h) for h in headers]
    for r in rows:
        for i, cell in enumerate(r):
            widths[i] = max(widths[i], len(cell))

    sep = "  "
    print(sep.join(h.ljust(widths[i]) for i, h in enumerate(headers)))
    print(sep.join("-" * w for w in widths))
    for r in rows:
        print(sep.join(cell.ljust(widths[i]) for i, cell in enumerate(r)))


def print_tree(spans: list[dict], tz_offset: float) -> None:
    by_trace: dict[str, list[dict]] = {}
    for s in spans:
        by_trace.setdefault(s["trace_id"], []).append(s)

    for tid, items in by_trace.items():
        items.sort(key=lambda x: x["t1"] or datetime.max.replace(tzinfo=timezone.utc))
        span_ids = {x["span_id"] for x in items}
        children: dict[str | None, list[dict]] = {}
        for x in items:
            pid = x["parent_id"] if x["parent_id"] in span_ids else None
            children.setdefault(pid, []).append(x)

        print(f"\nTrace {tid}")

        def walk(pid: str | None, prefix: str = "") -> None:
            kids = children.get(pid, [])
            for idx, node in enumerate(kids):
                last = idx == len(kids) - 1
                branch = "└─ " if last else "├─ "
                dur = f"{node['dur_ms']:.2f}ms" if node["dur_ms"] is not None else "-"
                st = status_badge(node["attrs"])
                t_loc = fmt_local(node["t1"], tz_offset)
                print(f"{prefix}{branch}{node['name']}  ({dur}, {st}, @{t_loc}) [{short_id(node['span_id'], 6)}]")
                walk(node["span_id"], prefix + ("   " if last else "│  "))

        walk(None, "")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--format", choices=["jsonl", "table", "tree"], default="jsonl")
    ap.add_argument("--tz", type=float, default=-3.0, help="UTC offset em horas (padrão -3)")
    args = ap.parse_args()

    spans = extract_spans(sys.stdin.read())
    if args.format == "jsonl":
        for s in spans:
            print(
                json.dumps(
                    {
                        "name": s["name"],
                        "trace_id": s["trace_id"],
                        "span_id": s["span_id"],
                        "parent_id": s["parent_id"],
                        "start_time": s["start_time"],
                        "end_time": s["end_time"],
                        "dur_ms": s["dur_ms"],
                        "attrs": s["attrs"],
                    },
                    ensure_ascii=False,
                )
            )
    elif args.format == "table":
        print_table(spans, args.tz)
    else:
        print_tree(spans, args.tz)


if __name__ == "__main__":
    main()
