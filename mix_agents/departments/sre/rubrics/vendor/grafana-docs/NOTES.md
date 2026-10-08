# Grafana documentation — "Dashboard best practices" and "Alerting fundamentals" — read, not vendored

- URLs: https://grafana.com/docs/grafana/latest/dashboards/build-dashboards/best-practices/ and
  https://grafana.com/docs/grafana/latest/alerting/fundamentals/ (read 2026-10-07). Sources live in the grafana/grafana
  repository under `docs/sources/` (commit b6bf67fc266a2e1e194fa4000f16fa3241d47aa5 on 2026-10-07).
- Licence: the repository's LICENSE is the GNU Affero General Public License v3.0; `docs/` ships no separate licence file and
  the documentation page displays no licence statement. With AGPL copyleft on the repository and no documented docs licence,
  the text is not copied here; the practices are summarised below in our own words.

Dashboard practices (our words):
1. Decide the monitoring strategy before building dashboards: what the service is for, which signals say it is healthy, who
   looks at the dashboard and in what situation.
2. Every dashboard answers one question or tells one story; a dashboard without a stated purpose is removed.
3. Organise dashboards in a hierarchy: an overview per service or team with drill-downs into detail dashboards, so a reader
   descends from "is it healthy" to "which component" to "which instance".
4. Use an established method for the top level: USE (utilisation, saturation, errors) for resources, RED (rate, errors,
   duration) for request-driven services.
5. Name dashboards meaningfully, record the owner by name or tag, and mark throwaway ones with a prefix such as TEST or TMP.
6. Keep units consistent and normalised across panels and dashboards (percentages rather than raw counters where the
   comparison matters) so readers do not convert in their heads.
7. Reuse through template variables instead of copying dashboards per environment or instance; duplication is how sprawl starts.
8. Reduce cognitive load: few panels per view, each readable at a glance; add text panels and panel descriptions for context.
9. Review regularly and delete what nobody uses.

Alerting fundamentals (our words): an alert rule has a query, a condition, an evaluation interval and a pending period
before it fires; labels route it to contact points through notification policies; annotations carry the summary, the
description and a runbook link; silences and mute timings suppress known noise; rules are grouped and evaluated together.

How the department uses it: `checklists/dashboards.md` (purpose, hierarchy, USE/RED, units, templating, ownership) and the
annotation/runbook rule in `checklists/alerting.md`.
