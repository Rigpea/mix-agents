# C4 model (c4model.com) — notes, read 2026-10-07

Source: https://c4model.com/ (pages: abstractions, diagrams, diagrams/notation, diagrams/checklist). Licence stated in the
site footer: "Creative Commons Attribution 4.0 International License". No public source repository for the site text was
found (searched GitHub 2026-10-07), so the vendoring script cannot pin it; these notes restate the model with attribution to
the C4 model / Simon Brown. Quotes are marked.

## Abstractions
- Person: "actors, roles, personas, named individuals, etc" who use software systems.
- Software system: "made up of one or more containers (applications and data stores)".
- Container: a separately runnable or deployable unit (an application or a data store) that holds "one or more components".
- Component: "implemented by one or more code elements (classes, interfaces, objects, functions, etc)".
- Code: the lowest level (classes, interfaces, functions).

## Core diagrams (scope, elements, audience)
- System Context: the system in its environment; the system, its users and the external systems it talks to; every
  stakeholder, technical or not; the starting point.
- Container: zoom into one system; its containers (applications, databases, services) and how they communicate; technical
  people and architects; "sufficient for most software development teams".
- Component: zoom into one container; its major building blocks and their interactions; architects and developers.
- Code: classes/interfaces inside a component; developers; optional, many teams skip it (generate from tooling if wanted).
Supplementary: System Landscape (many systems in an enterprise), Dynamic (interactions over time), Deployment
(infrastructure and runtime topology).

## Notation rules (quoted)
- "The type of every element should be explicitly specified (e.g. Person, Software System, Container or Component)."
- "Every element should have a short description, to provide an 'at a glance' view of key responsibilities."
- "Every container and component should have a technology explicitly specified."
- "Every line should represent a unidirectional relationship."
- "Every line should be labelled, the label being consistent with the direction and intent of the relationship."
- "Relationships between containers should have a technology/protocol explicitly labelled."
- Each diagram needs "a title describing the diagram type and scope (e.g. 'System Context diagram for My Software System')".
- "Every diagram should have a key/legend explaining the notation being used (e.g. shapes, colours, border styles, line
  types, arrow heads, etc)." Terms must be "understandable by all audiences, or explained in the diagram key/legend".
- Colour is not mandated; be "careful of things like black and white printers, color blindness, etc"; stay consistent.

## Review checklist (quoted items)
General: title; diagram type understood; scope understood; key/legend present.
Elements: name; type (level of abstraction); what it does; technology where applicable; acronyms, colours, shapes, icons,
border styles and sizes all explained.
Relationships: every arrow labelled with intent; description matches direction; technology where applicable; acronyms,
colours, arrow heads, line styles explained.
