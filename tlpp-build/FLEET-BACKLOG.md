# Fleet improvements queued from the TLPP build (owner-approved direction; build after the current step)

1. DONE 2026-10-08 22:10 (commit in mix-agents; first real run on the hairline video: level 4/10, 47% moving, 750 ms bursts, choreography of four steps for $0.012). **Video references in the design interview**: video file or page URL -> frames at scene changes + motion pass (timing, easing,
   stagger, trigger) -> a structured description (layout, type, colour, iconography, numbered animation choreography) -> enters
   the interview as a reference -> the build re-creates the feel on our own pages; compliance watches for copied assets.
   Owner's framing: "video -> a prompt describing the website from the video (style, animation) -> feed as reference -> replicate
   with our product in mind." First test: the hairline isometric video from 2026-10-08.
2. DONE 2026-10-08 22:03 (`fleet.py asset <url> <path> --repo PATH`, allowlisted hosts, sha256 in docs/assets/ASSETS.md; builders write NEEDS-ASSET lines). **Operator-approved asset fetch for builders**: the Codex sandbox has no network; a tool that fetches allowlisted, pinned
   assets (htmx, fonts, icon sets) with recorded hashes, so a build never blocks on a library file (seen 2026-10-08).
3. DONE 2026-10-08 19:55 (ESCALATE_STREAK_STOP = 3 in the manager; fired correctly on the security pass). **Owner-gate escalations stop early**: when a review says the criteria cannot be met by any worker action, block the objective
   for the owner after two identical refusals instead of looping to the attempt cap (eight attempts burned on 2026-10-08).
4. DONE 2026-10-09 23:40 (`fleet.py objective @path`; `tlpp_step.sh` writes quoted text to a file first). **Objective text never in argv**: a process-matching kill hit a running step whose argument list quoted the command being matched.
5. DONE 2026-10-10 00:50 (`classify_failures` in the harness; manager `INTEGRATION`/`REBUILD` events). **Integration failures are classified before a replan**: flaky (passes alone) and pre-existing (fails at the base revision) failures are recorded and the objective proceeds; a regression on a direct build goes back to the builder in its worktree, never to worker-tier follow-ups (eight dead attempts on the docs pass).
