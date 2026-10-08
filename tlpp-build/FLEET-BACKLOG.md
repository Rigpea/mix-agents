# Fleet improvements queued from the TLPP build (owner-approved direction; build after the current step)

1. **Video references in the design interview**: video file or page URL -> frames at scene changes + motion pass (timing, easing,
   stagger, trigger) -> a structured description (layout, type, colour, iconography, numbered animation choreography) -> enters
   the interview as a reference -> the build re-creates the feel on our own pages; compliance watches for copied assets.
   Owner's framing: "video -> a prompt describing the website from the video (style, animation) -> feed as reference -> replicate
   with our product in mind." First test: the hairline isometric video from 2026-10-08.
2. **Operator-approved asset fetch for builders**: the Codex sandbox has no network; a tool that fetches allowlisted, pinned
   assets (htmx, fonts, icon sets) with recorded hashes, so a build never blocks on a library file (seen 2026-10-08).
3. **Owner-gate escalations stop early**: when a review says the criteria cannot be met by any worker action, block the objective
   for the owner after two identical refusals instead of looping to the attempt cap (eight attempts burned on 2026-10-08).
