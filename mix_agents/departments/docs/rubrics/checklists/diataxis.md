## Diátaxis checklist (restated from the Diátaxis framework, evildmp/diataxis-documentation-framework @ 957c09ca, CC BY-SA 4.0; our wording, attributed)

The four kinds (one page serves one kind; mixing them is the root of most documentation problems)
- MUST classify every page with the compass before writing it: content that informs ACTION and serves ACQUISITION of skill is a tutorial; ACTION + APPLICATION of skill is a how-to guide; COGNITION + APPLICATION is reference; COGNITION + ACQUISITION is explanation. Two questions decide it: action or cognition? acquisition (study) or application (work)?
- MUST keep the four kinds in four places (a `tutorials/`, `how-to/`, `reference/`, `explanation/` split, or equivalent nav sections) and link across them rather than blending them into one page.
- MUST NOT put teaching inside a how-to guide, task steps inside reference, or background theory inside a tutorial; move it and link instead.

Tutorials (a lesson; learning-oriented; the user learns by doing)
- MUST give the learner something meaningful to do that succeeds every time when the steps are followed; MUST say at the start what they will build and see ("In this tutorial we will create and deploy ...", never "you will learn ...").
- MUST use concrete, specific steps with visible results early and often; MUST NOT offer choices, abstractions, explanation or completeness; the only explanation allowed is the minimum needed to make the next step make sense.
- MUST be re-run on every release of the product it teaches: tutorials break first when the product changes.

How-to guides (goal-oriented; serve the work of an already competent user)
- MUST be titled by the user's goal or problem ("How to configure retry back-off"), never by the machinery ("The settings page"); MUST assume the reader knows what they want and can follow instructions.
- MUST contain action only: no digressions, no teaching, no reference tables (link to reference instead); SHOULD stay adaptable to real-world variations rather than one narrow path.
- SHOULD exist for every capability the product is meant to be used for: the list of how-to guides is the product's advertised capabilities.

Reference (information-oriented; describes the machinery; consulted, not read)
- MUST describe and only describe: neutral, austere, complete, consistent; MUST NOT instruct, persuade or explain why.
- MUST mirror the structure of the product (modules, commands, endpoints in the order the code has them) so the map matches the territory; SHOULD be generated from the code where possible and verified against it where not.
- MUST use one consistent pattern for every entry (name, signature or syntax, parameters with types and defaults, return/response, errors, example).

Explanation (understanding-oriented; read away from the product)
- MUST answer a real "why" question; SHOULD make connections, give context (design decisions, history, constraints), discuss alternatives and trade-offs; MAY hold opinions and perspectives.
- MUST NOT contain step-by-step instructions or be required reading before someone can use the product; name it "Background", "Concepts", "Discussion" or "Explanation".

Compass as a repair tool
- When a page feels wrong, run the two questions again on each paragraph and move what does not belong; a page that answers both "how do I" and "why" is two pages.
