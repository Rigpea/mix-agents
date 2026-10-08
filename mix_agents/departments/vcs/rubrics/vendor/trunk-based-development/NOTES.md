# Trunk-Based Development (Paul Hammant) — read, not vendored

- URL: https://trunkbaseddevelopment.com/ (read 2026-10-07; pages "Short-Lived Feature Branches", "Branch for release",
  "Feature Flags").
- Licence: none found. The site footer reads "© 2017-2020: Paul Hammant. With Contributions from friends."; the source repository
  (paul-hammant/tbd) carries no licence. Summary in our own words only.

Summary (our words):
1. One shared trunk (main); developers integrate small changes frequently, at least daily, so divergence never accumulates.
2. Short-lived feature branches are acceptable when they live a couple of days at most, carry one developer's work, and are merged
   through a reviewed pull request; anything longer is a long-lived branch and the pattern's anti-pattern.
3. Release branches, when used, are cut from trunk late, receive only cherry-picked fixes, and are never merged back wholesale.
4. Incomplete work goes behind feature flags or "branch by abstraction" rather than into long branches.
5. The build on trunk must stay green; a broken trunk is fixed or reverted immediately.
6. Code review happens before the merge (PR) or synchronously (pairing), never as a separate later phase.
