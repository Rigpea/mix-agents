"""Architecture project-breakdown checks and graph renderer (department.yaml tool).

A breakdown lives at docs/architecture/plan-<slug>.md (sections per rubrics/checklists/breakdown.md): a Chunks table
`id | chunk | layer | depends on | contracts | size | acceptance` (optional `owner` and `status` columns; statuses follow the
studio board: inbox, validate, ready, in progress, review, done, parked, optionally `blocked`), a Contracts table `id | kind | provider | consumers | shape`
and a Milestones table `id | milestone | chunks | proves`. The checks parse those tables: known layers, S/M/L sizes, testable
acceptance, acyclic dependencies that name existing chunks, contracts whose consumers depend on their provider, a contract when
both frontend and backend chunks exist, milestones naming existing chunks, known statuses, a thin first slice (minor), done chunks
whose dependencies are not done (minor), more than one chunk in progress per owner (minor), no placeholders, and a generated graph
beside the plan that matches the plan's current content. Exit 1 = MATERIAL.

    python -m mix_agents.departments.architecture.checks [root]          # check every plan under docs/architecture/
    python -m mix_agents.departments.architecture.checks render [root]   # (re)generate docs/architecture/plan-<slug>.graph.html
    python -m mix_agents.departments.architecture.checks set [root] <plan-slug> <chunk-id> <status> [--owner NAME] [--blocked|--unblocked]
                                                                          # write a status (and owner) into the plan's Chunks table, re-render
    python -m mix_agents.departments.architecture.checks serve [root] [--port 8765]
                                                                          # local viewer on 127.0.0.1: status edits made on the graph are written
                                                                          # back into the plan file and the graph is re-rendered

The graph is a self-contained HTML file (no network, no dependencies): one column per layer (so two people can each take a
column), rows by dependency depth from the top down (everything above a chunk is finished before it), critical path by size
weight, hover highlighting of upstream and downstream chunks, layer / milestone / owner filters, a details panel.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

LAYERS = ["frontend", "shared", "backend", "data", "infra", "qa", "docs"]
SIZES = {"S": 1, "M": 3, "L": 5}
# The studio board (studio-ops/docs/github-workflow.md, 2026-10-16): Inbox -> Validate -> Ready -> In progress -> Review -> Done,
# plus Parked; blockers carry the `blocked` label. A chunk's status cell takes one of these (aliases below) and optionally `blocked`.
STATUSES = ["inbox", "validate", "ready", "in_progress", "review", "done", "parked"]
STATUS_ALIASES = {"not_done": "inbox", "todo": "inbox", "to_do": "inbox", "backlog": "inbox", "not_started": "inbox", "new": "inbox",
                  "triage": "validate", "validating": "validate", "planned": "ready", "wip": "in_progress", "doing": "in_progress",
                  "inprogress": "in_progress", "started": "in_progress", "in_review": "review", "reviewing": "review", "pr": "review",
                  "complete": "done", "completed": "done", "closed": "done", "merged": "done", "finished": "done",
                  "on_hold": "parked", "paused": "parked", "hold": "parked", "deferred": "parked", "later": "parked"}
WIP_LIMIT = 1                      # one active build issue per person (studio workflow rule 7)
CONTRACT_KINDS = {"endpoint", "event", "schema", "component", "file", "job"}
PLACEHOLDER = re.compile(r"\b(TODO|TBD|FIXME|lorem ipsum|someone|\?\?\?)\b", re.I)
WEAK_ACCEPTANCE = {"works", "done", "ok", "passes", "tested", "complete", "implemented"}
MAX_CHUNKS = 40
TEMPLATE = Path(__file__).with_name("graph_template.html")
HASH_META = re.compile(r'<meta name="plan-hash" content="([0-9a-f]{64})">')


def _tables(src: str):
    """Yield (heading, header_cells, rows[(line_no, cells)]) for every pipe table in a markdown file."""
    lines = src.splitlines()
    heading, i = "", 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("#"):
            heading = line.lstrip("#").strip()
        if line.strip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            header = [c.strip().lower() for c in line.strip().strip("|").split("|")]
            rows, j = [], i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                rows.append((j + 1, [c.strip() for c in lines[j].strip().strip("|").split("|")]))
                j += 1
            yield heading, header, rows
            i = j
            continue
        i += 1


def _col(header: list[str], *names: str) -> int | None:
    for n in names:
        for k, h in enumerate(header):
            if h == n or h.startswith(n):
                return k
    return None


def _ids(cell: str) -> list[str]:
    return [d.strip().strip("`") for d in re.split(r"[,;\s]+", cell or "") if d.strip() and d.strip().strip("`") not in ("-", "none", "—", "")]


def _status(cell: str) -> tuple[str | None, bool]:
    """(status or None when unknown, blocked flag) from a cell such as 'in progress', 'ready, blocked', 'Done'."""
    tokens = [t for t in re.split(r"[,;/+]+|\s+and\s+", cell.strip().lower()) if t.strip()]
    blocked = any(t.strip() in ("blocked", "blocker") for t in tokens)
    rest = [t.strip() for t in tokens if t.strip() not in ("blocked", "blocker")]
    if not rest:
        return ("inbox" if not blocked else "ready"), blocked
    key = re.sub(r"[\s-]+", "_", rest[0])
    key = STATUS_ALIASES.get(key, key)
    return (key if key in STATUSES else None), blocked


def _section(src: str, name: str) -> str:
    m = re.search(rf"^##\s+{re.escape(name)}\s*$(.*?)(?=^##\s|\Z)", src, flags=re.M | re.S)
    return (m.group(1).strip() if m else "")


def _cycle(graph: dict[str, list[str]]) -> list[str] | None:
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(n: str) -> list[str] | None:
        state[n] = 1; stack.append(n)
        for m in graph.get(n, []):
            if state.get(m) == 1:
                return stack[stack.index(m):] + [m]
            if state.get(m) is None:
                c = visit(m)
                if c:
                    return c
        stack.pop(); state[n] = 2
        return None

    for n in list(graph):
        if state.get(n) is None:
            c = visit(n)
            if c:
                return c
    return None


def _ancestors(graph: dict[str, list[str]], start: str) -> set[str]:
    seen: set[str] = set()
    todo = list(graph.get(start, []))
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        todo.extend(graph.get(n, []))
    return seen


def _critical_path(chunks: list[dict]) -> list[str]:
    """Longest weighted chain (S=1, M=3, L=5) through an acyclic dependency graph; [] when the graph has a cycle."""
    by_id = {c["id"]: c for c in chunks}
    best: dict[str, tuple[int, list[str]]] = {}
    visiting: set[str] = set()

    def longest(cid: str) -> tuple[int, list[str]]:
        if cid in best:
            return best[cid]
        if cid in visiting:
            raise ValueError("cycle")
        visiting.add(cid)
        w = SIZES.get(by_id[cid]["size"], 3)
        head: tuple[int, list[str]] = (0, [])
        for d in by_id[cid]["deps"]:
            if d in by_id:
                cand = longest(d)
                if cand[0] > head[0]:
                    head = cand
        visiting.discard(cid)
        best[cid] = (head[0] + w, head[1] + [cid])
        return best[cid]

    try:
        paths = [longest(c["id"]) for c in chunks]
    except ValueError:
        return []
    return max(paths, key=lambda p: p[0])[1] if paths else []


def parse_plan(path: Path, root: Path) -> tuple[dict, list[dict]]:
    """The plan as a JSON-able model plus the findings of the structural rules."""
    rel, src = str(path.relative_to(root)), path.read_text(encoding="utf-8", errors="replace")
    out: list[dict] = []

    def f(line, rule, msg, material=True):
        out.append({"file": rel, "line": line, "rule": rule, "message": msg, "material": material})

    for m in PLACEHOLDER.finditer(src):
        f(src.count("\n", 0, m.start()) + 1, "ARCH-PLAN-PLACEHOLDER", f"placeholder {m.group(0)!r}")
    title = (re.search(r"^#\s+(.+)$", src, flags=re.M) or [None, path.stem])[1].strip()
    model = {"title": title, "slug": path.stem, "goal": _section(src, "Goal")[:600], "layers": LAYERS, "weights": SIZES, "statuses": STATUSES,
             "chunks": [], "contracts": [], "milestones": [], "critical_path": [], "source": src}
    chunk_table = contract_table = milestone_table = None
    for heading, hdr, rows in _tables(src):
        if _col(hdr, "layer") is not None and _col(hdr, "id") is not None and chunk_table is None:
            chunk_table = (hdr, rows)
        elif _col(hdr, "provider") is not None and _col(hdr, "id") is not None and contract_table is None:
            contract_table = (hdr, rows)
        elif _col(hdr, "chunks") is not None and _col(hdr, "id") is not None and milestone_table is None:
            milestone_table = (hdr, rows)
    if chunk_table is None:
        f(1, "ARCH-PLAN-NO-CHUNK-TABLE", "plan has no Chunks table with id and layer columns")
        return model, out

    hdr, rows = chunk_table
    ci, ct, cl, cd, cc, cs, ca, co, cst = (_col(hdr, "id"), _col(hdr, "chunk", "title"), _col(hdr, "layer"), _col(hdr, "depends", "deps"),
                                           _col(hdr, "contract"), _col(hdr, "size"), _col(hdr, "acceptance"), _col(hdr, "owner"),
                                           _col(hdr, "status", "state"))
    chunks: list[dict] = []
    for line, r in rows:
        get = lambda c: (r[c].strip() if c is not None and c < len(r) else "")
        cid = get(ci).strip("`")
        if not cid:
            continue
        layer = get(cl).lower()
        if layer not in LAYERS:
            f(line, "ARCH-PLAN-LAYER", f"chunk {cid}: layer {layer!r} is not one of {', '.join(LAYERS)}")
        size = get(cs).upper()[:1]
        if size not in SIZES:
            f(line, "ARCH-PLAN-SIZE", f"chunk {cid}: size {get(cs)!r} is not S, M or L")
        acc = get(ca)
        if ca is None or len(acc.split()) < 3 or acc.strip(".!").lower() in WEAK_ACCEPTANCE or PLACEHOLDER.search(acc):
            f(line, "ARCH-PLAN-ACCEPTANCE", f"chunk {cid}: acceptance is not a testable sentence: {acc!r}")
        owner = get(co).strip("-— ") if co is not None else ""      # optional: who takes the chunk when two people split the work
        status, blocked = _status(get(cst)) if cst is not None else ("inbox", False)   # optional: the studio board status
        if status is None:
            f(line, "ARCH-PLAN-STATUS", f"chunk {cid}: status {get(cst)!r} is not one of {', '.join(STATUSES)} (optionally with 'blocked')")
            status = "inbox"
        chunks.append({"id": cid, "title": get(ct) or cid, "layer": layer, "deps": _ids(get(cd)), "contracts": _ids(get(cc)),
                       "size": size if size in SIZES else "M", "acceptance": acc, "owner": owner, "status": status, "blocked": blocked,
                       "line": line, "milestones": []})
    ids = {c["id"] for c in chunks}
    dups = {c["id"] for c in chunks if sum(1 for x in chunks if x["id"] == c["id"]) > 1}
    for d in sorted(dups):
        f(1, "ARCH-PLAN-DUPLICATE-ID", f"chunk id {d} appears more than once")
    graph = {c["id"]: c["deps"] for c in chunks}
    for c in chunks:
        for d in c["deps"]:
            if d not in ids:
                f(c["line"], "ARCH-PLAN-DEP-UNKNOWN", f"chunk {c['id']} depends on {d!r}, which is not in the table")
    cyc = _cycle({k: [d for d in v if d in ids] for k, v in graph.items()})
    if cyc:
        f(1, "ARCH-PLAN-CYCLE", "dependency cycle: " + " -> ".join(cyc))
    if len(chunks) > MAX_CHUNKS:
        f(1, "ARCH-PLAN-TOO-BIG", f"{len(chunks)} chunks (over {MAX_CHUNKS}): split into sub-plans per slice", material=False)
    by_id = {c["id"]: c for c in chunks}
    for c in chunks:
        if c["status"] == "done":
            undone = [d for d in c["deps"] if d in by_id and by_id[d]["status"] != "done"]
            if undone:
                f(c["line"], "ARCH-PLAN-DONE-BEFORE-DEPS", f"chunk {c['id']} is done but depends on {', '.join(undone)}, not done", material=False)
    wip: dict[str, int] = {}
    for c in chunks:
        if c["status"] == "in_progress" and c["owner"]:
            wip[c["owner"]] = wip.get(c["owner"], 0) + 1
    for owner, n in sorted(wip.items()):
        if n > WIP_LIMIT:
            f(1, "ARCH-PLAN-WIP", f"{owner} has {n} chunks in progress; the studio board allows one active build issue per person", material=False)

    contracts: list[dict] = []
    if contract_table is not None:
        hdr, rows = contract_table
        ki, kk, kp, kc, ks = _col(hdr, "id"), _col(hdr, "kind"), _col(hdr, "provider"), _col(hdr, "consumer"), _col(hdr, "shape")
        for line, r in rows:
            get = lambda c: (r[c].strip() if c is not None and c < len(r) else "")
            kid = get(ki).strip("`")
            if not kid:
                continue
            kind = get(kk).lower()
            if kind not in CONTRACT_KINDS:
                f(line, "ARCH-PLAN-CONTRACT-KIND", f"contract {kid}: kind {kind!r} is not one of {', '.join(sorted(CONTRACT_KINDS))}")
            provider, consumers, shape = get(kp).strip("`"), _ids(get(kc)), get(ks)
            if provider not in ids:
                f(line, "ARCH-PLAN-CONTRACT-UNKNOWN", f"contract {kid}: provider {provider!r} is not a chunk")
            for u in consumers:
                if u not in ids:
                    f(line, "ARCH-PLAN-CONTRACT-UNKNOWN", f"contract {kid}: consumer {u!r} is not a chunk")
                elif provider in ids and u != provider and provider not in _ancestors(graph, u):
                    f(line, "ARCH-PLAN-CONTRACT-DEP", f"contract {kid}: consumer {u} does not depend on provider {provider} (directly or through other chunks)")
            if len(shape.split()) < 3 or PLACEHOLDER.search(shape):
                f(line, "ARCH-PLAN-CONTRACT-SHAPE", f"contract {kid}: shape must name the concrete interface, got {shape!r}")
            contracts.append({"id": kid, "kind": kind, "provider": provider, "consumers": consumers, "shape": shape})
    contract_ids = {k["id"] for k in contracts}
    for c in chunks:
        for k in c["contracts"]:
            if k not in contract_ids:
                f(c["line"], "ARCH-PLAN-CONTRACT-UNKNOWN", f"chunk {c['id']} names contract {k!r}, which is not in the Contracts table")
    layers_present = {c["layer"] for c in chunks}
    if {"frontend", "backend"} <= layers_present and not contracts:
        f(1, "ARCH-PLAN-NO-CONTRACT", "the plan has frontend and backend chunks but no contract between them")

    milestones: list[dict] = []
    if milestone_table is not None:
        hdr, rows = milestone_table
        mi, mt, mc, mp = _col(hdr, "id"), _col(hdr, "milestone", "title", "name"), _col(hdr, "chunks"), _col(hdr, "proves")
        for line, r in rows:
            get = lambda c: (r[c].strip() if c is not None and c < len(r) else "")
            mid = get(mi).strip("`")
            if not mid:
                continue
            members = _ids(get(mc))
            for u in members:
                if u not in ids:
                    f(line, "ARCH-PLAN-MILESTONE-UNKNOWN", f"milestone {mid} names chunk {u!r}, which is not in the table")
            milestones.append({"id": mid, "title": get(mt) or mid, "chunks": members, "proves": get(mp)})
        if milestones and {"frontend", "backend"} <= layers_present:
            first_layers = {c["layer"] for c in chunks if c["id"] in set(milestones[0]["chunks"])}
            if not {"frontend", "backend"} <= first_layers:
                f(1, "ARCH-PLAN-NO-SLICE", f"first milestone {milestones[0]['id']} touches {sorted(first_layers) or 'no'} layers; a thin slice "
                                           "spans frontend and backend", material=False)
        covered = {u for m in milestones for u in m["chunks"]}
        for c in chunks:
            if c["id"] not in covered:
                f(c["line"], "ARCH-PLAN-ORPHAN", f"chunk {c['id']} is in no milestone", material=False)
    for m in milestones:
        for c in chunks:
            if c["id"] in m["chunks"]:
                c["milestones"].append(m["id"])
    for c in chunks:
        c.pop("line", None)
    model.update(chunks=chunks, contracts=contracts, milestones=milestones, critical_path=_critical_path(chunks) if not cyc else [])
    return model, out


def plan_hash(model: dict) -> str:
    return hashlib.sha256(json.dumps(model, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def graph_path(plan: Path) -> Path:
    return plan.with_name(plan.stem + ".graph.html")


def render_html(model: dict) -> str:
    data = json.dumps(model, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.read_text(encoding="utf-8").replace("__PLAN_HASH__", plan_hash(model)).replace("/*__PLAN_JSON__*/null", data)


def _plans(root: Path) -> list[Path]:
    base = root / "docs" / "architecture"
    return sorted(p for p in base.rglob("plan-*.md") if p.is_file()) if base.exists() else []


def render(root: Path) -> list[Path]:
    written = []
    for plan in _plans(root):
        model, _ = parse_plan(plan, root)
        target = graph_path(plan)
        target.write_text(render_html(model), encoding="utf-8")
        written.append(target)
    return written


def scan(root: Path) -> list[dict]:
    out: list[dict] = []
    for plan in _plans(root):
        model, findings = parse_plan(plan, root)
        out.extend(findings)
        rel = str(plan.relative_to(root))
        target = graph_path(plan)
        if not target.exists():
            out.append({"file": rel, "line": 1, "rule": "ARCH-PLAN-GRAPH-MISSING", "material": True,
                        "message": f"no generated graph at {target.name}; run: python -m mix_agents.departments.architecture.checks render ."})
        else:
            m = HASH_META.search(target.read_text(encoding="utf-8", errors="replace"))
            if not m or m.group(1) != plan_hash(model):
                out.append({"file": rel, "line": 1, "rule": "ARCH-PLAN-GRAPH-STALE", "material": True,
                            "message": f"{target.name} was generated from an older version of the plan; re-run the render command"})
    return out


STATUS_WORDS = {"in_progress": "in progress"}


def rewrite_chunk_cells(src: str, chunk_id: str, *, status: str | None = None, blocked: bool | None = None, owner: str | None = None) -> str:
    """The plan text with one chunk's status/owner cells changed in the Chunks table; the columns are added when absent.
    Everything else is kept byte for byte. Raises KeyError when the chunk id is not in the table."""
    lines = src.splitlines(keepends=True)
    i = 0
    while i < len(lines) - 1:
        line = lines[i]
        if line.strip().startswith("|") and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            header = [c.strip().lower() for c in line.strip().strip("|").split("|")]
            if _col(header, "id") is not None and _col(header, "layer") is not None:
                break
        i += 1
    else:
        raise KeyError("no Chunks table")
    header_cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
    lower = [c.lower() for c in header_cells]
    added = []
    if owner is not None and _col(lower, "owner") is None:
        header_cells.append("owner"); lower.append("owner"); added.append("")
    if (status is not None or blocked is not None) and _col(lower, "status", "state") is None:
        header_cells.append("status"); lower.append("status"); added.append("inbox")
    ci, co, cst = _col(lower, "id"), _col(lower, "owner"), _col(lower, "status", "state")
    if added:
        lines[i] = "| " + " | ".join(header_cells) + " |\n"
        lines[i + 1] = "|" + "---|" * len(header_cells) + "\n"
    j, found = i + 2, False
    while j < len(lines) and lines[j].strip().startswith("|"):
        cells = [c.strip() for c in lines[j].strip().strip("|").split("|")]
        cells += [""] * (len(header_cells) - len(cells))
        if added:
            for k, default in enumerate(added):
                cells[len(header_cells) - len(added) + k] = default
        if cells[ci].strip("`") == chunk_id:
            found = True
            if owner is not None:
                cells[co] = owner.strip() or "-"
            if status is not None or blocked is not None:
                cur_status, cur_blocked = _status(cells[cst]) if cells[cst] else ("inbox", False)
                new_status = status if status is not None else (cur_status or "inbox")
                key = re.sub(r"[\s-]+", "_", new_status.strip().lower())
                key = STATUS_ALIASES.get(key, key)
                if key not in STATUSES:
                    raise ValueError(f"status {status!r} is not one of {', '.join(STATUSES)}")
                new_blocked = blocked if blocked is not None else cur_blocked
                cells[cst] = STATUS_WORDS.get(key, key) + (", blocked" if new_blocked else "")
        if added or cells[ci].strip("`") == chunk_id:
            lines[j] = "| " + " | ".join(cells) + " |\n"
        j += 1
    if not found:
        raise KeyError(f"chunk {chunk_id} is not in the Chunks table")
    return "".join(lines)


def _plan_file(root: Path, slug: str) -> Path:
    name = slug if slug.startswith("plan-") else f"plan-{slug}"
    name = name[:-3] if name.endswith(".md") else name
    if not re.fullmatch(r"plan-[A-Za-z0-9_.-]+", name):
        raise KeyError(f"bad plan name {slug!r}")
    p = root / "docs" / "architecture" / f"{name}.md"
    if not p.is_file():
        raise KeyError(f"no plan {p.relative_to(root)}")
    return p


def set_status(root: Path, slug: str, chunk_id: str, status: str | None = None, *, blocked: bool | None = None, owner: str | None = None) -> dict:
    """Write one chunk's status/owner into its plan and re-render the graph; returns the new model."""
    plan = _plan_file(root, slug)
    plan.write_text(rewrite_chunk_cells(plan.read_text(encoding="utf-8"), chunk_id, status=status, blocked=blocked, owner=owner), encoding="utf-8")
    model, _ = parse_plan(plan, root)
    graph_path(plan).write_text(render_html(model), encoding="utf-8")
    return model


def serve(root: Path, port: int = 8765, *, started=None) -> None:
    """A local viewer (127.0.0.1 only): GET /, /<plan>.graph.html, /api/plans, /api/plans/<slug>; POST /api/plans/<slug>/chunks/<id>
    with {status?, blocked?, owner?} writes the plan file and re-renders. No authentication: it binds to the loopback interface only
    and edits files the caller already owns."""
    import json as _json
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
            self.send_response(code); self.send_header("Content-Type", ctype + "; charset=utf-8"); self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(body)

        def _json(self, code: int, obj) -> None:
            self._send(code, _json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def log_message(self, fmt, *args):  # quiet
            pass

        def do_GET(self):
            path = self.path.split("?")[0]
            try:
                if path == "/":
                    items = "".join(f'<li><a href="/{p.stem}.graph.html">{p.stem}</a></li>' for p in _plans(root))
                    self._send(200, f"<!doctype html><meta charset=utf-8><title>Plans</title><h1>Plans</h1><ul>{items or '<li>no plans under docs/architecture/</li>'}</ul>".encode(), "text/html")
                elif path == "/api/plans":
                    self._json(200, [{"slug": p.stem, "title": parse_plan(p, root)[0]["title"]} for p in _plans(root)])
                elif path.startswith("/api/plans/"):
                    self._json(200, parse_plan(_plan_file(root, path[len("/api/plans/"):]), root)[0])
                elif path.endswith(".graph.html"):
                    plan = _plan_file(root, path.strip("/")[: -len(".graph.html")])
                    model, _ = parse_plan(plan, root)
                    html = render_html(model)
                    graph_path(plan).write_text(html, encoding="utf-8")
                    self._send(200, html.encode("utf-8"), "text/html")
                else:
                    self._json(404, {"error": "not found"})
            except KeyError as e:
                self._json(404, {"error": str(e)})

        def do_POST(self):
            m = re.fullmatch(r"/api/plans/([^/]+)/chunks/([^/]+)", self.path.split("?")[0])
            if not m:
                return self._json(404, {"error": "not found"})
            try:
                body = _json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                model = set_status(root, m.group(1), m.group(2), body.get("status"), blocked=body.get("blocked"), owner=body.get("owner"))
                self._json(200, model)
            except (KeyError, ValueError) as e:
                self._json(400, {"error": str(e)})

    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    if started is not None:
        started(httpd)
    print(f"plan viewer on http://127.0.0.1:{httpd.server_address[1]}/  (Ctrl-C to stop)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def main(argv: list[str]) -> int:
    flags = [a for a in argv[1:] if a.startswith("--")]
    args = [a for a in argv[1:] if not a.startswith("--")]
    mode = args[0] if args and args[0] in ("render", "set", "serve", "checks", "check") else "check"
    if args and args[0] == mode:
        args = args[1:]
    root = (Path(args[0]) if args else Path(".")).resolve()
    if mode == "render":
        for p in render(root):
            print(f"wrote {p.relative_to(root)}")
        return 0
    if mode == "set":
        if len(args) < 4:
            print("usage: checks set <root> <plan-slug> <chunk-id> <status> [--owner NAME] [--blocked|--unblocked]"); return 2
        owner = next((f.split("=", 1)[1] for f in flags if f.startswith("--owner=")), None)
        if owner is None and "--owner" in flags:
            print("write the owner as --owner=NAME"); return 2
        blocked = True if "--blocked" in flags else (False if "--unblocked" in flags else None)
        try:
            model = set_status(root, args[1], args[2], args[3], blocked=blocked, owner=owner)
        except (KeyError, ValueError) as e:
            print(f"error: {e}"); return 1
        c = next(c for c in model["chunks"] if c["id"] == args[2])
        print(f"{model['slug']}: {c['id']} -> {c['status']}{' (blocked)' if c['blocked'] else ''}{' owner ' + c['owner'] if c['owner'] else ''}; graph re-rendered")
        return 0
    if mode == "serve":
        port = int(next((f.split("=", 1)[1] for f in flags if f.startswith("--port=")), 8765))
        serve(root, port)
        return 0
    findings = scan(root)
    for x in findings:
        print(f"{'MATERIAL' if x['material'] else 'MINOR'} {x['file']}:{x['line']} {x['rule']}: {x['message']}")
    for plan in _plans(root):
        model, _ = parse_plan(plan, root)
        if model["critical_path"]:
            weight = sum(SIZES.get(c["size"], 3) for c in model["chunks"] if c["id"] in set(model["critical_path"]))
            done = sum(1 for c in model["chunks"] if c["status"] == "done")
            print(f"{plan.relative_to(root)}: {len(model['chunks'])} chunks, {done} done, critical path {' -> '.join(model['critical_path'])} (weight {weight})")
    print(f"architecture plan checks: {sum(x['material'] for x in findings)} material, {sum(not x['material'] for x in findings)} minor")
    return 1 if any(x["material"] for x in findings) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
