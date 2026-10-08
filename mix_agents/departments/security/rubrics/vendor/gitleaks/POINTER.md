# Gitleaks — vendored by the vcs department and installed as the git_ops secret gate

Not duplicated here. README and `.pre-commit-hooks.yaml` are at:

    mix_agents/departments/vcs/rubrics/vendor/gitleaks/   (LICENSE: MIT; SOURCE.txt has the pinned commit)

Installed locally: gitleaks 8.30.1 (Homebrew). The fleet runs it on every staged change before a commit
(`gitleaks git --pre-commit --staged --redact`, exit 1 blocks; see mix_agents/git_ops/checks.py and GIT-006).
