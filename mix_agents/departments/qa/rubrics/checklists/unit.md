## Unit test checklist (distilled from pytest docs `how-to/fixtures`, `parametrize`, `assert`, `mark`, `monkeypatch`, `tmp_path`, `usage` (MIT) and Vitest `guide/features`, `mocking`, `coverage`, `filtering` (MIT))

pytest
- MUST use plain `assert` with expressions pytest can introspect (`assert result == expected`); custom messages only when the expression is not self-explanatory. Floating-point and timing comparisons MUST use `pytest.approx`. [assert]
- MUST use fixtures for setup, not module-level globals or `setUp` classes; prefer function scope; wider scopes (`module`, `session`) only for expensive, read-only resources, and then the fixture MUST not be mutated by tests. [fixtures]
- MUST parametrise variants with `@pytest.mark.parametrize` (ids readable) instead of copy-pasted tests or loops inside one test. [parametrize]
- MUST use `tmp_path` / `tmp_path_factory` for files; never write into the repository or the home directory. [tmp_path]
- MUST use `monkeypatch` (`setattr`, `setenv`, `delenv`, `chdir`) for environment and attribute changes; it undoes itself after the test. [monkeypatch]
- MUST register custom marks (`[tool.pytest.ini_options] markers = [...]`) and SHOULD run with `--strict-markers`; unknown marks are typos. [mark]
- `skip`/`skipif` MUST carry a reason; `xfail` MUST be `strict=True` and carry a reason and, where possible, `raises=`. [skipping]
- MUST NOT `time.sleep` in a unit test; a unit test that needs the wall clock is an integration test or a design problem. [strategy.md]
- MUST NOT mock the unit under test's own logic or over-mock collaborators to the point where the test proves only that mocks return what they were told; mocks stand in for external boundaries only. [Fowler]
- MUST keep one behaviour per test and name it after the behaviour and condition (`test_rejects_blank_id_with_line_number`).
- Test files live under `tests/`, named `test_*.py`; the harness collects them with `python -m pytest -q -v -p no:cacheprovider` (project `addopts` respected). Collection errors count as failures.
- A `conftest.py` SHOULD hold shared fixtures; `pythonpath = ["."]` (or a package install) MUST make the code importable in a clean checkout.

Vitest (JS/TS projects)
- Uses Jest-compatible `expect`; `vi.fn()`, `vi.mock()`, `vi.spyOn()` for mocking; `vi.useFakeTimers()` for time instead of real waits. [features, mocking]
- Coverage via `@vitest/coverage-v8` (default provider) or `@vitest/coverage-istanbul`; thresholds in `test.coverage.thresholds`. [coverage]
- Filter by name or file (`vitest run -t "name"`, path args); `describe.only`/`test.only` MUST NOT be committed. [filtering]
- Snapshot tests MUST be reviewed on creation and update; an unreviewed `-u` run is not evidence. [snapshot]

What the harness checks after every attempt (fleet rules)
- The run itself: executed / passed / failed counted from pytest's summary or progress glyphs; a project whose `addopts` has `-q` still reports counts.
- `test_writing` tasks may change files under `tests/` only; other edits are reverted by the harness and reported.
