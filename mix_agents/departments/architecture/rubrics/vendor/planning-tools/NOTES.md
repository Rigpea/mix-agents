# Project-planning tools evaluated for the breakdown extension — notes, read 2026-10-16

None of these is copied: they are runtimes or products, not knowledge texts, or their licence does not allow vendoring. The
ideas the department keeps are listed per tool in our own words. The skill texts that ARE vendored (all MIT) sit beside this
directory: `britt-claude-code-skills/` (project-planning, issue-decomposition, dependency-mapping, timeline-planning,
architecture-diagramming), `superpowers/` (brainstorming, writing-plans), `petestewart-claude-skills/` (plan, project-planner)
and `spec-kit/` (plan and tasks templates).

## Shrimp Task Manager (cjo4m06/mcp-shrimp-task-manager, MIT, TypeScript MCP server)
- Plans, analyses, splits and verifies tasks for an agent; tasks carry dependencies and the server orders execution by them.
- Ships a React task viewer (`tools/task-viewer`) and an optional web GUI.
- Kept: "atomic, verifiable units with explicit dependencies" and "a viewer the human reads" are the two requirements the
  department's plan table and generated graph meet. Not adopted as a runtime: the fleet's Manager loop already owns the task
  graph and evidence.

## Backlog.md (MrLesk/Backlog.md, MIT, CLI + web Kanban)
- One Markdown file per task inside the repository with acceptance criteria, Definition of Done, milestones and dependencies;
  a `backlog browser` web board with drag-and-drop; "what a task waits on and what waits on it" shown per task.
- Kept: plans as plain Markdown in the repository, acceptance criteria per task, dependencies visible from both ends (the
  generated graph highlights upstream and downstream on hover). Not adopted: a second task store beside the fleet's state.

## Task Master (eyaltoledano/claude-task-master, MIT with Commons Clause)
- Parses a PRD into tasks with dependencies, priorities and subtasks; validates dependencies; CLI and MCP.
- The Commons Clause forbids selling or hosting the tool itself; copying any of it into the fleet is avoided.
- Kept: PRD → tasks as the entry point (the department reads `docs/product/PRD*.md` first) and mechanical dependency validation
  (`checks.py`: unknown ids, cycles).

## Spec Kit (github/spec-kit, MIT) — vendored templates
- specify → plan → tasks → implement; `tasks-template.md` groups tasks by a foundational phase and then one phase per user
  story, marks parallelisable tasks `[P]`, and uses `backend/src/`, `frontend/src/` path conventions for web apps.
- Kept: foundational chunks first, then one slice per story; parallelism expressed structurally (no shared dependency) rather
  than by flag.

## Graph libraries (Cytoscape.js v3.34.4, dagre v2.0.0, cytoscape.js-dagre v4.0.1; all MIT)
- Considered for the interactive view. Cytoscape with the dagre layout gives layered DAGs with pan, zoom and selection
  (435 KB + 42 KB + 46 KB minified; cytoscape-dagre 4.x declares a peer dependency on cytoscape ^3.2.22).
- Not vendored: the department's viewer is a dependency-free SVG swimlane renderer (`graph_template.html`, one lane per
  layer, columns by dependency depth, critical path, hover highlighting, filters, details panel) and the generated HTML must open
  offline with no CDN. They remain the upgrade path if a plan outgrows a swimlane (hundreds of chunks).
