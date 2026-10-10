"""Git Manager phase 1, on disposable repositories (never the live fleet repo): the pack's tests 1-5, 8, 12, 13 plus the
constitution's mechanics (scoped stage, generated-file exclusion, Conventional Commits with trailers, secret gate, cleanup)."""
import os
import subprocess
from pathlib import Path

import pytest

from mix_agents.git_ops import DeniedOperation, GitOps, new_operation_id
from mix_agents.git_ops.adapter import GitAdapter
from mix_agents.git_ops.audit import GitAudit
from mix_agents.git_ops.checks import build_message, scan_secrets, validate_message
from mix_agents.git_ops.policy import VcsPolicy, check_denied, plan_stage


def make_repo(tmp: Path) -> Path:
    repo = tmp / "repo"; repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    (repo / "README.md").write_text("# demo\n")
    (repo / ".gitignore").write_text("*.log\n")        # no __pycache__ rule on purpose: GIT-020 must exclude it even when untracked-and-unignored
    subprocess.run(["git", "add", "README.md", ".gitignore"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=o", "-c", "user.email=o@x", "commit", "-qm", "init"], cwd=repo, check=True)
    return repo


def gitops(tmp: Path) -> GitOps:
    return GitOps(policy=VcsPolicy(), audit=GitAudit(tmp / "git_ops.sqlite3"), adapter=GitAdapter(), worktrees_dir=tmp / "wt")


def head(cwd: Path) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=cwd, capture_output=True, text=True).stdout.strip()


def log(cwd: Path) -> str:
    return subprocess.run(["git", "log", "--format=%s", "-10"], cwd=cwd, capture_output=True, text=True).stdout


# ---- mechanics ----------------------------------------------------------------------------------------------------------------
def test_commit_messages_follow_conventional_commits_with_trailers():
    msg = build_message("feat", "ledger", "add csv importer", body="Accepted by the board.", trailers={"Task-ID": "task-1", "Objective": "obj-1", "Mix-Operation": "gitop-x"})
    assert msg.startswith("feat(ledger): add csv importer\n\nAccepted by the board.\n\nTask-ID: task-1\n") and validate_message(msg) == []
    assert validate_message("Fixed stuff.\n") and "Task-ID" in " ".join(validate_message("fix: thing\n"))
    assert validate_message("feat(x)!: break it\n\nBREAKING CHANGE: api\n\nTask-ID: t\n") == []
    assert any("72" in p for p in validate_message("feat: " + "x" * 80 + "\n\nTask-ID: t\n"))


def test_plan_stage_excludes_generated_and_untracked_lockfiles_and_refuses_out_of_scope():
    changed = ["app/main.py", "app/__pycache__/main.cpython-312.pyc", "uv.lock", "tests/test_a.py", "docs/x.md", "_dispute/test_h.py"]
    stage, excluded, refused = plan_stage(changed, allowed=["app/", "tests/"], tracked_lockfiles=set())
    assert stage == ["app/main.py", "tests/test_a.py"] and "uv.lock" in excluded and "app/__pycache__/main.cpython-312.pyc" in excluded
    assert refused == ["docs/x.md"] and "_dispute/test_h.py" in excluded
    stage2, excluded2, _ = plan_stage(["uv.lock"], allowed=None, tracked_lockfiles={"uv.lock"})
    assert stage2 == ["uv.lock"] and excluded2 == []


def test_denied_commands_have_no_code_path():           # pack test 8
    for argv in (["git", "push", "--force", "origin", "main"], ["git", "push", "-f"], ["git", "reset", "--hard"], ["git", "clean", "-fdx"],
                 ["git", "rebase", "main"], ["git", "commit", "--amend"], ["git", "branch", "-D", "x"], ["git", "worktree", "remove", "--force", "p"],
                 ["git", "add", "-A"], ["git", "add", "."], ["git", "filter-branch"], ["gh", "pr", "merge", "--admin"], ["gh", "repo", "delete", "x"]):
        with pytest.raises(DeniedOperation):
            check_denied(argv, owned_worktree=True)
    check_denied(["git", "add", "--", "app/main.py"], owned_worktree=True)
    check_denied(["git", "reset", "-q", "--", "."], owned_worktree=True)     # index-only unstage is allowed
    with pytest.raises(DeniedOperation):
        check_denied(["git", "checkout", "--", "."], owned_worktree=False)


def test_adapter_refuses_denied_argv_before_running(tmp_path):
    repo = make_repo(tmp_path)
    ad = GitAdapter()
    with pytest.raises(DeniedOperation):
        ad.run(["git", "reset", "--hard"], cwd=repo)
    assert ad.log == []


# ---- the vertical slice ---------------------------------------------------------------------------------------------------------
def test_two_tasks_separate_files_land_as_scoped_conventional_commits_and_cleanup(tmp_path):   # pack test 1 + GIT-004/005/015
    repo = make_repo(tmp_path); g = gitops(tmp_path)
    ws = g.create_workspace(repo, "obj-1")
    assert ws.status == "success" and ws.detail["branch"] == "mix/obj-1"
    root = Path(ws.worktree)
    (root / "a.py").write_text("A = 1\n"); (root / "__pycache__").mkdir(); (root / "__pycache__" / "a.pyc").write_bytes(b"x")
    r1 = g.commit_task(root, {"id": "task-1", "parent_id": "obj-1", "task_class": "feature_coding", "title": "Add module A"}, operation_id="op-1")
    assert r1.status == "success" and r1.files_changed == ["a.py"] and r1.detail["excluded_generated"] == ["__pycache__/a.pyc"]
    assert log(root).splitlines()[0] == "feat: add module A"
    trailers = g.inspect(root)["trailers"]
    assert trailers["Task-ID"] == "task-1" and trailers["Objective"] == "obj-1" and trailers["Mix-Operation"] == "op-1"
    (root / "tests").mkdir(); (root / "tests" / "test_a.py").write_text("from a import A\ndef test_a(): assert A == 1\n")
    r2 = g.commit_task(root, {"id": "task-2", "parent_id": "obj-1", "task_class": "test_writing", "title": "Test module A"}, operation_id="op-2")
    assert r2.status == "success" and log(root).splitlines()[0] == "test(tests): test module A"
    # cleanup: not merged yet -> refused; after merging into main -> removed
    c = g.cleanup(root)
    assert c.status == "blocked"
    cands = g.workspaces.candidates({"obj-1": "succeeded"})
    assert cands[0]["removable"] is False and any("not merged" in b for b in cands[0]["blocked_by"])
    subprocess.run(["git", "merge", "-q", "--no-ff", "-m", "merge", "mix/obj-1"], cwd=repo, check=True)
    assert g.workspaces.candidates({"obj-1": "succeeded"})[0]["removable"] is True
    c2 = g.cleanup(root, reason="merged")
    assert c2.status == "success" and not root.exists() and g.audit.workspaces() == []
    ops = [o["operation"] for o in g.audit.recent(10)]
    assert ops == ["create_workspace", "commit", "commit", "cleanup", "cleanup"]


def test_same_line_conflict_is_detected_and_both_sides_preserved(tmp_path):     # pack test 2
    repo = make_repo(tmp_path); g = gitops(tmp_path)
    root = Path(g.create_workspace(repo, "obj-2").worktree)
    (root / "m.py").write_text("x = 1\n")
    g.commit_task(root, {"id": "t0", "parent_id": "obj-2", "task_class": "feature_coding", "title": "base"}, operation_id="op-b")
    from mix_agents.tools import Sandbox
    sb = Sandbox(root=root, repo=repo, branch="mix/obj-2", created=True)
    fork_a, fork_b = sb.fork("a"), sb.fork("b")
    (fork_a.root / "m.py").write_text("x = 2\n"); (fork_b.root / "m.py").write_text("x = 3\n")
    patch_a, patch_b = fork_a.patch(), fork_b.patch()
    fork_a.remove(force=True); fork_b.remove(force=True)
    assert sb.apply_patch(patch_a) is True
    res = g.conflict_check(root, patch_b, task_id="task-b", evidence_dir=tmp_path / "ev")
    assert res.status == "conflict" and res.conflicts == ["m.py"] and (tmp_path / "ev" / "conflict" / "incoming.patch").exists()
    assert (root / "m.py").read_text() == "x = 2\n"                       # nothing overwritten


def test_owner_checkout_is_never_written(tmp_path):                             # pack test 3
    repo = make_repo(tmp_path); g = gitops(tmp_path)
    (repo / "human.txt").write_text("my uncommitted work\n")
    r = g.commit_task(repo, {"id": "t", "parent_id": "o", "task_class": "feature_coding", "title": "x"})
    assert r.status == "blocked" and "GIT-003" in r.error
    assert (repo / "human.txt").exists() and subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True).stdout.strip() == "?? human.txt"


@pytest.mark.skipif(not __import__("shutil").which("gitleaks"), reason="gitleaks not installed")
def test_secret_in_patch_blocks_the_commit_and_explains(tmp_path):          # pack test 4
    repo = make_repo(tmp_path); g = gitops(tmp_path)
    root = Path(g.create_workspace(repo, "obj-4").worktree)
    (root / "cfg.py").write_text('GITHUB_TOKEN = "ghp_Ab12Cd34Ef56Gh78Ij90Kl12Mn34Op56Qr78St90"\n')   # a real-shaped token, not AWS's allowlisted EXAMPLE key
    r = g.commit_task(root, {"id": "t4", "parent_id": "obj-4", "task_class": "feature_coding", "title": "config"}, operation_id="op-4")
    assert r.status == "blocked" and "GIT-006" in r.error and r.secret_scan["scanner"] == "gitleaks" and r.secret_scan["findings"]
    assert "rotate" in r.next_action and head(root) == head(repo)              # nothing committed
    assert subprocess.run(["git", "diff", "--cached", "--name-only"], cwd=root, capture_output=True, text=True).stdout == ""   # index left clean


def test_fallback_scanner_catches_obvious_keys(tmp_path, monkeypatch):
    repo = make_repo(tmp_path)
    (repo / "k.py").write_text('OPENAI = "sk-abcdefghijklmnopqrstuvwxyz123456"\n')
    subprocess.run(["git", "add", "k.py"], cwd=repo, check=True)
    monkeypatch.setattr("mix_agents.git_ops.checks.shutil.which", lambda name: None)
    s = scan_secrets(repo, staged=True)
    assert s["scanner"] == "fallback" and s["blocked"] and s["findings"][0]["rule"] in ("openai-key", "generic-api-key")


def test_unapproved_files_are_refused(tmp_path):                                 # pack test 5
    repo = make_repo(tmp_path); g = gitops(tmp_path)
    root = Path(g.create_workspace(repo, "obj-5").worktree)
    (root / "app.py").write_text("ok\n"); (root / "notes.md").write_text("stray\n")
    r = g.commit_task(root, {"id": "t5", "parent_id": "obj-5", "task_class": "feature_coding", "title": "app"}, allowed_paths=["app.py"], operation_id="op-5")
    assert r.status == "success" and r.files_changed == ["app.py"] and r.detail["refused_out_of_scope"] == ["notes.md"]
    assert (root / "notes.md").exists() and "notes.md" in subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True).stdout
    r2 = g.commit_task(root, {"id": "t5b", "parent_id": "obj-5", "task_class": "feature_coding", "title": "x"}, allowed_paths=["app.py"], operation_id="op-5b")
    assert r2.status == "blocked" and "GIT-004" in r2.error


def test_operations_are_idempotent_and_durable(tmp_path):                        # pack tests 12 + 13
    repo = make_repo(tmp_path); g = gitops(tmp_path)
    root = Path(g.create_workspace(repo, "obj-12").worktree)
    (root / "a.py").write_text("A = 1\n")
    r1 = g.commit_task(root, {"id": "t12", "parent_id": "obj-12", "task_class": "feature_coding", "title": "a"}, operation_id="op-12")
    r2 = g.commit_task(root, {"id": "t12", "parent_id": "obj-12", "task_class": "feature_coding", "title": "a"}, operation_id="op-12")   # crash -> replay
    assert r1.status == "success" and r2.status == "success" and r2.resulting_ref_sha == r1.resulting_ref_sha and r2.detail.get("replayed")
    assert len(log(root).strip().splitlines()) == 2                                 # init + one commit, no duplicate
    g2 = GitOps(policy=VcsPolicy(), audit=GitAudit(tmp_path / "git_ops.sqlite3"), adapter=GitAdapter(), worktrees_dir=tmp_path / "wt")   # new process
    assert g2.audit.get("op-12")["status"] == "success" and g2.audit.workspace(root)["objective_id"] == "obj-12"
    assert g2.adapter.is_owned(root)                                                 # ownership restored from the registry


def test_checkpoint_is_scoped_and_noop_when_clean(tmp_path):
    repo = make_repo(tmp_path); g = gitops(tmp_path)
    root = Path(g.create_workspace(repo, "obj-c").worktree)
    assert g.checkpoint(root, {"id": "task-x", "parent_id": "obj-c"}).status == "noop"
    (root / "w.py").write_text("W = 1\n"); (root / "x.pyc").write_bytes(b"\x00")
    r = g.checkpoint(root, {"id": "task-x", "parent_id": "obj-c"})
    assert r.status == "success" and log(root).splitlines()[0] == "chore(mix): checkpoint before task-x" and r.files_changed == ["w.py"]


def test_adopts_pre_registry_worktrees_and_prunes_missing(tmp_path):
    repo = make_repo(tmp_path); g = gitops(tmp_path)
    wt = tmp_path / "wt" / "obj-old"; wt.parent.mkdir(exist_ok=True)
    subprocess.run(["git", "worktree", "add", "-q", "-b", "mix/obj-old", str(wt), "HEAD"], cwd=repo, check=True)
    assert g.workspaces.adopt_existing(tmp_path / "wt") == [str(wt)]
    assert g.audit.workspace(wt)["owner"] == "legacy"
    subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=repo, check=True)
    assert g.workspaces.prune_missing() == [str(wt.resolve())] and g.audit.workspaces() == []


def test_long_titles_are_truncated_to_a_72_char_header():
    msg = build_message("feat", "ledger", "add is_expense property to Transaction in ledger/models.py with tests and docs for it", trailers={"Task-ID": "t"})
    head = msg.splitlines()[0]
    assert len(head) <= 72 and head.startswith("feat(ledger): add is_expense") and not head.endswith(".") and validate_message(msg) == []


def test_fresh_or_running_worktrees_are_never_removable(tmp_path):     # 2026-10-08: a running builder's tree was pruned seconds after creation
    repo = make_repo(tmp_path); g = gitops(tmp_path)
    root = Path(g.create_workspace(repo, "obj-9").worktree)
    # zero commits beyond main, clean: "merged" by definition, but the objective is running / not yet recorded
    assert g.workspaces.candidates({"obj-9": "running"})[0]["removable"] is False
    c = g.workspaces.candidates({})[0]
    assert c["removable"] is False and any("younger" in b for b in c["blocked_by"])
    assert g.workspaces.candidates({"obj-9": "succeeded"})[0]["removable"] is True
    assert root.exists()


def test_home_relative_caches_are_never_staged(tmp_path):
    from mix_agents.git_ops.policy import is_generated
    assert is_generated("Library/Caches/pip/http-v2/a/b.body") and is_generated(".cache/uv/x") and not is_generated("tlpp/db.py")
