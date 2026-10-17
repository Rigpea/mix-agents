# Project plan: saved searches with email alerts

## Goal
A signed-in user saves a search, names it, picks a daily or weekly alert, manages saved searches on a settings page and receives an email when new results appear. Proof: the end-to-end test `tests/e2e/test_saved_search_alert.py` passes against a seeded database.

## Shape
Containers touched: the FastAPI monolith (Python 3.12, HTMX pages), PostgreSQL, the in-process job runner (ADR 0014), the SMTP sender (ADR 0009). The split falls at the HTTP boundary: the frontend chunks are server-rendered templates with small HTMX islands; the backend chunks are routers, services and the alert job. Critical path: D1 -> B1 -> B2 -> F2 -> Q2.

## Chunks
| id | chunk | layer | depends on | contracts | size | acceptance | owner | status |
|---|---|---|---|---|---|---|---|---|
| D1 | saved_search table and migration | data | - | K2 | S | alembic upgrade head creates saved_search with the columns of K2 and downgrade removes it | ann | done |
| D2 | alert_run table | data | D1 | - | S | one row per alert run with sent_at and result_count, indexed by saved_search_id | ann | done |
| B1 | SavedSearch model and repository | backend | D1 | K2 | S | unit tests cover create, list by user, delete and the unique name per user rule | ann | done |
| B2 | POST /api/v1/saved-searches | backend | B1 | K1 | M | contract test posts a search and gets 201 with the body of K1; a duplicate name gets 409 | ann | review |
| B3 | GET and DELETE /api/v1/saved-searches | backend | B1 | K3 | S | listing returns only the caller's searches; delete of another user's search is 404 | ann | in progress |
| B4 | alert job: diff results and send email | backend | B2, D2 | K4 | L | a saved search with new results since the last run produces exactly one email and one alert_run row | bo | ready, blocked |
| S1 | search query serialiser | shared | - | - | S | a results-page query round-trips through serialise and parse without loss | bo | done |
| F1 | Save-this-search island on the results page | frontend | S1, B2 | K1 | M | clicking Save opens a name and cadence form and a successful post shows the saved badge without a full reload | bo | in progress |
| F2 | saved searches on the settings page | frontend | B3 | K3 | M | the settings page lists saved searches with cadence and a delete control that removes the row via HTMX | bo | ready |
| F3 | alert email template | frontend | B4 | K4 | S | the email renders the new results with links and an unsubscribe link that opens the settings page | bo | inbox |
| Q1 | contract tests for the three endpoints | qa | B2, B3 | K1, K3 | S | the OpenAPI examples and the contract tests agree on every status code | ann | validate |
| Q2 | end-to-end alert test | qa | F1, F2, F3 | - | M | seeded user saves a search, a new result appears, the job runs, one email is captured by the fake SMTP sink | bo | parked |

## Contracts
| id | kind | provider | consumers | shape |
|---|---|---|---|---|
| K1 | endpoint | B2 | F1, Q1 | POST /api/v1/saved-searches {name, query, cadence: daily or weekly} returns 201 {id, name, query, cadence, created_at} |
| K2 | schema | D1 | B1 | saved_search(id uuid pk, user_id fk, name text, query jsonb, cadence text, created_at timestamptz, unique(user_id, name)) |
| K3 | endpoint | B3 | F2, Q1 | GET /api/v1/saved-searches returns 200 [{id, name, cadence, last_run_at}]; DELETE /api/v1/saved-searches/{id} returns 204 |
| K4 | job | B4 | F3 | run_alerts(now) selects due searches, renders alert_email.html with {search, new_results, unsubscribe_url} and sends via the SMTP sender |

## Milestones
| id | milestone | chunks | proves |
|---|---|---|---|
| M1 | save a search end to end | D1, B1, B2, S1, F1 | a user saves a search from the results page and sees it persisted after reload |
| M2 | manage and alert | D2, B3, B4, F2, F3 | saved searches are listed and deleted; the job sends one email per search with new results |
| M3 | verified | Q1, Q2 | contract and end-to-end tests pass in CI |

## Risks and rabbit holes
- Diffing results between runs needs a stable result identity; if the search index lacks one, B4 grows into an L+ chunk.
- B4 is blocked until the result identity question is settled (see Open questions).
- No-gos: no push notifications, no shared saved searches between users.

## Open questions
- Cadence time of day (owner): fixed 07:00 server time, or per user?
