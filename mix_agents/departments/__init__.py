"""Departments: the pipeline is generic machinery; a department pack describes the function it performs.

A pack supplies the roles (who leads, who oversees, which workers exist and the prompt each plays), the
capabilities each role runs on, the skills (vendored rubrics injected into prompts), the tools workers may use,
what counts as evidence that a task is done, and the reassign chains. The Manager loop, budget guard, router,
telemetry, sandbox, parallel waves, CTO escalation and receipts never change between departments.

`load_department("engineering")` reproduces the fleet exactly as it behaved before departments existed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

DEPARTMENTS_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Department:
    name: str
    lead_role: str                                  # the Claude role that decomposes, evaluates (engineering: technical_manager)
    oversight_role: str                             # the Claude role that reviews plans and guides struggling work (technical_ceo)
    role_prompts: dict[str, str]                    # role -> system prompt ("the role it is to play")
    plan_roles: tuple[str, ...]                     # roles the lead may assign in a plan (never the frontier roles)
    worker_roles: tuple[str, ...]                   # API-worker capabilities (budget-guarded, OpenRouter)
    claude_roles: tuple[str, ...]                   # subscription roles
    reassign_chain: dict[str, list[str]]            # default chain when a role exhausts its retries (policies.yaml may override)
    evidence: str                                   # what proves a task done: "tests" (harness runs pytest) | "audit" (design audits + screenshots)
    default_worker_role: str                        # where an unknown planned role is coerced to
    escalation_roles: tuple[str, ...] = ()          # worker roles whose learned policy may promote them to a stronger role
    rubrics_dir: Path | None = None                 # vendored skill texts (MIT) for this department
    catalogue_dir: Path | None = None               # design: DESIGN.md catalogue
    prompt_fns: dict[str, Callable] = field(default_factory=dict)   # decompose/review/replan/... builders
    min_rounds: int = 0                             # tool-loop rounds a worker task gets at least (design pages need more than small code tasks)
    min_task_cap_usd: float = 0.0                   # per-task API cap floor (design pages with 16k-token writes measured above the $0.25 engineering cap)
    direct_build: bool = False                      # the objective goes to default_worker_role as ONE whole task (no decomposition); the board judges the audited output
    direct_task_class: str = "feature_coding"       # task class recorded for direct builds
    description: str = ""                           # one line the front desk routes on ("design = pages, screens ...")

    def prompt(self, role: str) -> str:
        return self.role_prompts.get(role) or ""

    def chain(self, role: str, override: dict[str, list[str]] | None = None) -> list[str]:
        if override and role in override:
            return list(override[role])
        return list(self.reassign_chain.get(role, []))

    def rubric(self, name: str) -> str:
        """Text of a vendored rubric file (empty string when the department has none)."""
        if not self.rubrics_dir:
            return ""
        p = self.rubrics_dir / name
        return p.read_text(encoding="utf-8") if p.exists() else ""


_REGISTRY: dict[str, Callable[[], Department]] = {}


def register(name: str, factory: Callable[[], Department]) -> None:
    _REGISTRY[name] = factory


def load_department(name: str = "engineering") -> Department:
    if name not in _REGISTRY:
        # import side effect registers the built-in packs
        import importlib
        try:
            importlib.import_module(f"mix_agents.departments.{name}")
        except ModuleNotFoundError:
            raise KeyError(f"unknown department {name!r}; known: {sorted(_REGISTRY) or ['engineering', 'design']}") from None
    return _REGISTRY[name]()


def evidence_collector(kind: str):
    """The harness-side evidence collector for a department's evidence kind: "audit" (design) or "backend"; None for "tests"
    (the plain pytest evidence in tools.collect_evidence). Called by the worker agent, the Claude role agent and the Manager."""
    if kind == "audit":
        from mix_agents.departments.design.audit import collect_design_evidence
        return collect_design_evidence
    if kind == "backend":
        from mix_agents.departments.backend.audit import collect_backend_evidence
        return collect_backend_evidence
    if kind.startswith("checks:"):
        from mix_agents.departments.common.evidence import collect_checks_evidence
        return collect_checks_evidence
    if kind.startswith("artifact:"):
        from mix_agents.departments.common.evidence import collect_artifact_evidence
        return collect_artifact_evidence
    return None


def extra_worker_tools(kind: str, sb):
    """Department tools handed to API workers in a sandbox (design: check_layout/check_tokens/make_svg; backend: check_backend)."""
    if kind == "audit":
        from mix_agents.departments.design.worker_tools import design_tools
        return design_tools(sb)
    if kind == "backend":
        from mix_agents.departments.backend.worker_tools import backend_tools
        return backend_tools(sb)
    return None


def department_names() -> list[str]:
    # a directory counts only once it has a pack definition (research forks drop knowledge in first, the pack comes later)
    return sorted(p.name for p in DEPARTMENTS_DIR.iterdir() if p.is_dir() and (p / "__init__.py").exists() and p.name not in ("common",)
                  and not p.name.startswith("_") and any((p / f).exists() for f in ("roles.yaml", "department.yaml", "prompts.py")))


def department_descriptions() -> dict[str, str]:
    """name -> one-line routing description (packs without one get a generic line)."""
    out = {}
    for n in department_names():
        try:
            d = load_department(n)
            out[n] = d.description or {"engineering": "everything else: general code, scripts, fixes, refactors",
                                       "design": "pages, screens, components, styling, layout, visual polish of a web UI",
                                       "backend": "HTTP APIs, endpoints, services, databases, models, migrations, auth, background jobs, observability, deployment config",
                                       "vcs": "git branches, commits, pull requests, releases, versioning, changelogs, repository hygiene"}.get(n, n)
        except Exception:  # noqa: BLE001
            continue
    return out
