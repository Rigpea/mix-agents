## FastAPI checklist (distilled from zhanymkanov/fastapi-best-practices README and AGENTS.md (MIT) and fastapi/full-stack-fastapi-template backend: app/api/deps.py, app/core/config.py, app/core/security.py, app/main.py, app/api/main.py (MIT))

Layout
- MUST organise by domain, not by file type: `src/<domain>/{router.py, schemas.py, models.py, service.py, dependencies.py, exceptions.py, constants.py, config.py}` plus `src/{config.py, database.py, exceptions.py, main.py}`; one `APIRouter` per domain included from `main.py` (`api_router.include_router(users.router)`) [FastAPI BP "Project Structure"; template `api/main.py`].
- MUST name request/response models after the operation (`PostCreate`, `PostResponse`), keep ORM models out of the API surface, and put reusable validation in dependencies.
- Settings: MUST use `pydantic_settings.BaseSettings` read from the environment (`SettingsConfigDict(env_file=..., extra="ignore")`), split by domain when it grows (`AuthConfig`, `Config`), typed (`PostgresDsn`, `HttpUrl`, `EmailStr`), and MUST refuse default secrets outside development (`_enforce_non_default_secrets` raises on `"changethis"`) [FastAPI BP "Decouple Pydantic BaseSettings"; template `config.py`].

Async rules
- MUST NOT call blocking I/O or a sync SDK inside an `async def` route: it freezes the event loop for every request. Either make the route `def` (FastAPI runs it in the threadpool) or wrap the call in `run_in_threadpool` [FastAPI BP "Async Routes", AGENTS.md "Decision rule"].
- MUST use `async def` routes only with awaitable libraries (`httpx.AsyncClient`, async SQLAlchemy, `asyncio.sleep`); CPU-bound work goes to a worker process, not a thread, not the loop [FastAPI BP "CPU Intensive Tasks"].
- SHOULD NOT make routes sync "just because": the default Starlette threadpool is 40 threads and saturating it slows every sync route [AGENTS.md "Threadpool caveats"].
- SHOULD prefer `async def` dependencies; sync dependencies run in the threadpool [FastAPI BP "Prefer async dependencies"].

Dependencies
- MUST use `Annotated[T, Depends(fn)]` aliases (`SessionDep`, `CurrentUser`) instead of default-argument `Depends` [AGENTS.md; template `deps.py`].
- MUST validate inside dependencies, not only inject: `valid_post_id` loads the row and raises 404, so routes never repeat the lookup; chain dependencies (`valid_owned_post(post=Depends(valid_post_id), user=CurrentUser)`) [FastAPI BP "Beyond Dependency Injection", "Chain Dependencies"].
- Dependencies are cached per request: the same `Depends(x)` used five times runs once [AGENTS.md "Rules"].
- DB session: one `get_db()` generator yielding a session per request; auth: `OAuth2PasswordBearer(tokenUrl=...)`, `jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])`, invalid token -> 403 (template) or 401, inactive user rejected, `get_current_active_superuser` layered on `CurrentUser` [template `deps.py`].
- Passwords: `pwdlib.PasswordHash((Argon2Hasher(), BcryptHasher()))`, `verify_and_update` to upgrade legacy hashes; access tokens carry `exp` and `sub` only [template `security.py`].

Pydantic and responses
- MUST declare `response_model`, `status_code`, `summary`, `description`, `responses={...}` and `tags` on every route; without them the OpenAPI is not a contract [FastAPI BP "Docs"].
- SHOULD define a project `BaseModel` with the shared `model_config` (datetime serialisation to RFC 3339, `from_attributes=True` where ORM rows are returned) [FastAPI BP "Custom Base Model"].
- A `ValueError` raised in a schema validator becomes a 422 with a readable message; use it for field rules, not for business errors [FastAPI BP "ValueErrors"].
- Returning a Pydantic object from a route with `response_model` validates twice (dict -> model); return dicts/ORM rows and let `response_model` validate, or drop `response_model` when the return type annotation suffices [FastAPI BP "FastAPI response serialization"].
- SHOULD do joins, aggregation and JSON shaping in SQL and hydrate Pydantic only for response validation ("SQL-first, Pydantic-second") [AGENTS.md].

Database and migrations
- MUST set explicit naming conventions on `MetaData` (`ix_%(column_0_label)s`, `uq_%(table_name)s_%(column_0_name)s`, `ck_`, `fk_`, `pk_`) so migrations are deterministic [FastAPI BP "Set DB keys naming conventions"].
- Tables `lower_case_snake`, singular (`post`, `user`, `post_like`), grouped by prefix (`payment_account`), `_at` for datetimes, `_date` for dates, the same FK column name wherever it appears [AGENTS.md "Naming conventions"].
- Alembic: MUST generate every schema change as a migration; migrations MUST be static and reversible (`downgrade` implemented), with descriptive slugs and the dated file template `%%(year)d-%%(month).2d-%%(day).2d_%%(slug)s`; use the async template when the app is async [FastAPI BP "Migrations. Alembic"].
- Schema changes that touch live data MUST follow expand/contract: add the new column/table, backfill, switch reads, then drop in a later migration (see architecture.md `data/expand-contract-migration`).

Background work
- `BackgroundTasks` only for work under ~1 s whose loss is acceptable (it runs in-process after the response, no retry, lost if the worker dies); anything with retries, scheduling, rate limits or minutes of work goes to a task queue (Celery, Arq, RQ). "If you'd page someone when the task is lost, it doesn't belong in BackgroundTasks" [FastAPI BP, AGENTS.md "Background work"].

Testing
- MUST set up the async test client from day one: `httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test")` in a fixture; `pytest.mark.asyncio`; never `async_asgi_testclient` [FastAPI BP "Set tests client async from day 0"].
- MUST override dependencies in tests (`app.dependency_overrides[get_db] = ...`) for the test database and for auth, and reset them after [AGENTS.md "Override dependencies in tests"].
- MUST run `ruff` (lint + format) with the project's configuration before finishing [FastAPI BP "Use ruff"].

Anti-patterns the reviewer flags (from AGENTS.md "Anti-patterns"): sync DB/HTTP call in an `async def` route; a single giant `settings`; `Depends()` as default argument; business logic in the router; ORM objects returned directly; raw SQL built with f-strings; `BackgroundTasks` for work that must not be lost; migrations with dynamic structure or without `downgrade`.
