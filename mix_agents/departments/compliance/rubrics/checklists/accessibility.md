## Accessibility checklist (distilled from WCAG 2.2 (W3C Document License, vendored under rubrics/vendor/wcag22), the ARIA Authoring Practices Guide patterns (W3C licence, vendored) and the axe-core rule descriptions (MPL-2.0, vendored); fleet rules marked [fleet])

Target: WCAG 2.2 Level AA for every page, screen and component the fleet ships; Level A criteria are never traded away. Success criteria are cited as `SC x.y.z`; the file under `vendor/wcag22/guidelines/sc/22/` has the normative text.

Perceivable
- MUST give every image an `alt`: descriptive for informative images, `alt=""` for decorative ones, the link's purpose for a linked image; icon fonts and inline SVG get `aria-label` or `aria-hidden="true"` [SC 1.1.1; axe `image-alt`, `svg-img-alt`].
- MUST provide captions for pre-recorded video with audio and a transcript or audio description where the visuals carry meaning [SC 1.2.1-1.2.5].
- MUST express structure in markup, not only in appearance: headings with `h1`-`h6` in order without skipping levels, lists with `ul`/`ol`, tables with `th` and `scope` or headers, form groups with `fieldset`/`legend` [SC 1.3.1; axe `heading-order`, `list`, `th-has-data-cells`].
- MUST keep reading order in the DOM equal to the visual order; CSS `order` and absolute positioning never reorder meaning [SC 1.3.2].
- MUST NOT rely on colour, shape or position alone to convey state or instructions ("click the green button", a red border as the only error signal) [SC 1.3.3, 1.4.1].
- MUST use `autocomplete` tokens on fields that collect the user's own data (name, email, tel, street-address, cc-number, ...) [SC 1.3.5; the token list is in `vendor/wcag22/guidelines/input-purposes.html`].
- MUST meet contrast 4.5:1 for text and 3:1 for large text (24px, or 19px bold), UI component boundaries and state indicators, focus rings and graphics that carry meaning [SC 1.4.3, 1.4.11; axe `color-contrast`]. The design department's token checks compute this; this department re-checks shipped CSS.
- MUST remain usable at 200% zoom and at 320 CSS px width without two-dimensional scrolling; MUST NOT disable pinch zoom (`user-scalable=no`, `maximum-scale=1`) [SC 1.4.4, 1.4.10; axe `meta-viewport`].
- MUST survive user text-spacing overrides (line-height 1.5, paragraph spacing 2x, letter-spacing 0.12em, word-spacing 0.16em) without clipping; avoid fixed heights on text containers [SC 1.4.12].
- MUST make hover/focus-triggered content (tooltips, menus) dismissable with Escape, hoverable, and persistent until dismissed [SC 1.4.13].

Operable
- MUST make every function reachable and operable with the keyboard alone, with no trap; `div`/`span` with click handlers are not interactive elements: use `button`, `a[href]`, `input`, or add `role`, `tabindex="0"` and key handlers (Enter/Space) [SC 2.1.1, 2.1.2; fleet rule A11Y-CLICK-DIV].
- MUST NOT use positive `tabindex`; focus order follows the DOM [SC 2.4.3; fleet rule A11Y-TABINDEX].
- MUST show a visible focus indicator on every focusable element; `outline: none` is only acceptable when a `:focus-visible` style of at least 3:1 contrast and 2px perimeter replaces it [SC 2.4.7, 2.4.11 (AA: the focused element is not entirely hidden by sticky headers/footers), 2.4.13 (AAA, not required); fleet rule A11Y-OUTLINE-NONE].
- MUST provide a skip link or landmarks (`main`, `nav`, `header`, `footer`, `aside`) so repeated blocks can be bypassed [SC 2.4.1; axe `region`, `bypass`].
- MUST give every page a `<title>` that identifies the page and the site, and every `<html>` a `lang` attribute [SC 2.4.2, 3.1.1; axe `document-title`, `html-has-lang`, `html-lang-valid`; fleet rules A11Y-TITLE, A11Y-HTML-LANG].
- MUST make link text meaningful out of context ("Read the pricing guide", not "click here"); MUST NOT ship empty links or buttons (icon-only controls need `aria-label`) [SC 2.4.4; axe `link-name`, `button-name`; fleet rules A11Y-EMPTY-LINK, A11Y-EMPTY-BUTTON].
- MUST offer a single-pointer alternative to any drag operation (move buttons, drop-downs) [SC 2.5.7 (new in 2.2)].
- MUST size pointer targets at least 24x24 CSS px or keep 24px spacing between smaller targets, except inline links in text [SC 2.5.8 (new in 2.2)].
- MUST NOT auto-play audio or video with sound for more than 3 seconds without a pause/stop/mute control; prefer `muted` on autoplay [SC 1.4.2; fleet rule A11Y-AUTOPLAY].
- MUST NOT flash content more than three times per second [SC 2.3.1]; MUST let users pause, stop or hide anything that moves, blinks or auto-updates for more than 5 seconds [SC 2.2.2]; respect `prefers-reduced-motion`.
- MUST give adjustable or long time limits (warn, extend, or no limit) on sessions and timed interactions [SC 2.2.1].

Understandable
- MUST label every form control: a `<label for>` matching the control's `id`, a wrapping `<label>`, or `aria-label`/`aria-labelledby`; placeholder text is not a label [SC 1.3.1, 3.3.2, 4.1.2; axe `label`; fleet rule A11Y-INPUT-LABEL].
- MUST describe errors in text next to the field and in a summary, identify the field, say how to fix it, and keep the user's input; errors are announced (`aria-describedby`, `aria-invalid`, `role="alert"` or a live region) [SC 3.3.1, 3.3.3].
- MUST NOT make users re-enter information they already gave in the same process; auto-populate or offer to select it [SC 3.3.7 (new in 2.2)].
- MUST keep help (contact, chat, FAQ link) in the same relative place on every page where it appears [SC 3.2.6 (new in 2.2)].
- MUST NOT require a cognitive function test (memorise a password, solve a puzzle, transcribe a code) as the only way to log in: allow paste and password managers, offer magic links, passkeys, or object-recognition alternatives [SC 3.3.8 (new in 2.2); fleet: `autocomplete="current-password"`/`"one-time-code"` present, no `onpaste="return false"`].
- MUST NOT change context on focus or on input (auto-submit on select change, redirect on focus) without warning [SC 3.2.1, 3.2.2].
- MUST keep navigation order and component naming consistent across pages [SC 3.2.3, 3.2.4].

Robust
- MUST produce valid, non-duplicated `id`s and correctly nested elements; MUST give custom components a name, role and value state via ARIA that match an APG pattern (dialog, menu button, tabs, combobox, menubar are vendored under `vendor/aria-practices`) and manage focus the way the pattern says (dialog traps focus and returns it on close; tabs use roving tabindex; combobox exposes `aria-expanded`/`aria-activedescendant`) [SC 4.1.2; axe `aria-*` rules; APG].
- MUST prefer native elements over ARIA re-creations (a `<button>` needs no `role="button"`); the first rule of ARIA is not to use ARIA when HTML already does it [APG].
- MUST announce status messages (saved, N results, error count) with `role="status"`/`aria-live="polite"` without moving focus [SC 4.1.3].

Process [fleet]
- MUST run `python -m mix_agents.departments.compliance.checks .` before finishing; it scans markup for the fleet rules above and, when Chrome is available, runs axe-core on every static HTML page it finds and prints the violations with their axe rule ids (serious/critical are material).
- MUST record manual checks the scanner cannot do in the task notes: keyboard walk-through (Tab order, Escape, Enter/Space), 200% zoom, screen-reader names for custom components, reduced-motion behaviour.
- MUST NOT add an "accessibility overlay" script in place of fixing the markup.
