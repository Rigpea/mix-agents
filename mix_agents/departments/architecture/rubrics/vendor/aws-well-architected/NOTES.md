# AWS Well-Architected Framework — notes, read 2026-10-07

Source: https://docs.aws.amazon.com/wellarchitected/latest/framework/ (pillars page and the six design-principles pages).
Copyright Amazon Web Services; documentation terms, not an open licence; not copied. Used as a non-functional risk lens
(the questions, not the cloud products). Principle names are AWS's headings; the gists are ours.

- Operational excellence: organise teams around business outcomes; implement observability for actionable insights; safely
  automate where possible; make frequent, small, reversible changes; refine operations procedures frequently; anticipate
  failure; learn from all operational events and metrics; use managed services.
- Security: implement a strong identity foundation (least privilege, no long-lived static credentials); maintain
  traceability; apply security at all layers; automate security best practices; protect data in transit and at rest; keep
  people away from data; prepare for security events.
- Reliability: automatically recover from failure; test recovery procedures; scale horizontally to increase aggregate
  availability; stop guessing capacity; manage change through automation.
- Performance efficiency: democratise advanced technologies (consume as a service); go global in minutes; use serverless
  architectures; experiment more often; consider mechanical sympathy (match the technology to the access pattern).
- Cost optimisation: implement cloud financial management; adopt a consumption model; measure overall efficiency; stop
  spending on undifferentiated heavy lifting; analyse and attribute expenditure.
- Sustainability: understand your impact; establish sustainability goals; maximise utilisation; anticipate and adopt more
  efficient hardware and software; use managed services; reduce the downstream impact of your workloads.

How the department uses it: `checklists/nfr.md` asks one question per pillar for every design; the answer is a number, a
named mechanism, or "not applicable, because ...". Nothing here mandates AWS.
