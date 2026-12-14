# Tutorials Dojo brand, as used in the labs

The labs follow the design system of the Tutorials Dojo lab family (TD SystemDesign Lab, TD MergeLab), so a learner moving between them sees one product. Tokens live in `shared/lab-ui/tokens.css`. Use the tokens. Do not copy hex values into a lab page.

## Logo and lab mark

| File | Use |
|---|---|
| `td-logo-blue.png` (180 x 60, transparent) | The logo with the name. Top bar of every lab and the landing page, on paper. Show it at 34 to 44 px high. |
| `td-mark-black.png` | The black "TD" mark in the hand-drawn circle. For one-color print. |
| `favicon-32.png`, `icon-192.png`, `icon-270.png`, `apple-touch-icon.png` | The favicon set. Every page links `favicon-32.png` and `apple-touch-icon.png`, so the browser never asks for `/favicon.ico`. |
| `LAB_MARK` in `shared/lab-ui/lab.js` | The Claude Labs mark: a terminal plate in TD Blue over a compute-blue plate. Inline SVG, 24 px in a lab header. |

Header pattern, as in the other TD labs: logo, a 1 px hairline, the lab mark, then the name. In a lab, the mono id (`Lab 2`) in blue, then the lab title at 15 px, weight 600. Under 1024 px the logo and the hairline hide and the mark stays.

Don't recolor, stretch or add a shadow to the logo. Don't show it smaller than 24 px high.

## Color

One accent. Light slate paper for reading and choosing. A navy bench for the work: the editor, the terminal and the requests log.

| Token | Value | Use |
|---|---|---|
| `--td-blue` | `#0984e3` | TD Blue. Primary fill, the current mark, focus rings, progress. |
| `--td-blue-hover` | `#3a9ce9` | Primary hover. It gets lighter, not darker. |
| `--td-blue-700` | `#0670c2` | Blue text on paper: links, mono ids, task labels (5.1:1). |
| `--td-blue-50`, `-100` | `#f1f7fd`, `#dcebf9` | Tints: the current row, the predict box, blue borders. |
| `--ink-900`, `--ink-700` | slate `oklch(0.22 ...)`, `oklch(0.27 ...)` | Headings and body (17.3:1). |
| `--ink-500` | slate `oklch(0.48 ...)` | Secondary text (6.5:1). |
| `--bg`, `--sunken`, `--line` | slate paper, muted, hairline | Page, tab tracks and inline code, every 1 px rule. |
| `--ok`, `--ok-fill` | `oklch(0.52 0.11 168)`, `oklch(0.7 0.13 168)` | Done text (5.2:1) and the done mark. |
| `--bad` | `oklch(0.52 0.19 25)` | Fail text (6.1:1). |
| `--td-orange*` | amber `#fdcb6e` and its ink | The old name, now amber: "waiting, look here". Ink text on it, never white. |

Navy signals, each with one meaning:

| Token | Value | Meaning on navy |
|---|---|---|
| `--dk-0`, `--dk-1`, `--dk-2` | `#0f172a`, `#141d33`, `#1e293b` | Canvas, panel, raised. |
| `--dk-ink`, `--dk-ink-2`, `--dk-ink-3` | `#e2e8f0`, `#94a3b8`, `#7f8ea3` | Text, subtle, line numbers (5.0:1 or better). |
| `--dk-blue` | `#74b9ff` | You are here: the editor caret, the active tab, the line to type. |
| `--dk-green` | `#55efc4` | Passed, served. Also the shell prompt and its caret, as in the family's shell panel. |
| `--dk-gold` | `#fdcb6e` | Waiting, a warning. |
| `--dk-red` | `#ff7675` | Failing right now. Never a decoration. |

Text pairs are checked for WCAG AA (4.5:1). One known exception: white on `#0984e3` is 3.9:1, which passes for large text and UI parts but not for small body text. It matches the other TD labs. If the family moves its primary to a darker blue, change `--td-blue-600` and every button follows.

## Type

| Role | Font | Notes |
|---|---|---|
| Everything you read | Geist 400 to 600 | Headings are 600 with tight tracking (`--track-tight`). No 700 or 800. |
| Data | Geist Mono | Code, ids, counts, money and time with units. Never a sentence, label or heading. In a label such as "Task 3 of 7 · Investigate", only "Task 3 of 7" is mono. |

Two families in the whole lab, as in the shipped TD SystemDesign Lab (its `--font-cli` is Geist Mono; the older plan named JetBrains Mono for typed text). Both are self-hosted in `fonts/` (latin subset, variable weight, SIL Open Font License), so the labs work offline.

Scale: body 14 px, line 1.625. Lesson prose 15 px, line 1.7, at most 68ch. Labels 12 px at 500. Titles 15 px at 600, task titles 24 px at 600. Fluid `--fs-2xl` for the landing title, as on the SystemDesign Lab landing page.

Code colors: on navy, code is slate, not the signal hues, so each signal keeps one meaning. Keywords and names are white at 600, strings `#a9b8cc`, comments `--dk-ink-3` italic, operators `--dk-ink-2`. On paper, the same idea in ink tones.

## Shape, depth, space, motion

- Radius: plates 14 (`--r-lg`), containers 10 (`--r-md`), buttons and chips 8 (`--r-sm`), pills 4. Large plates on the landing page 18 to 22.
- Depth: flat. Hairlines mark structure. One lifted plate per page at most (`--shadow-2`).
- Lists are rows divided by hairlines, not stacks of cards.
- Space: 4 px steps (`--s-1` to `--s-8`).
- Motion: 150 to 200 ms, `--ease-out` (`cubic-bezier(0.16, 1, 0.3, 1)`). Only `transform` and `opacity`. A pressed button moves down 1 px. Nothing animates on keyboard shortcuts. Everything stops under `prefers-reduced-motion`.

## The four-state mark

Every progress indicator uses the same mark: an 18 px circle.

| State | Look |
|---|---|
| New | Hollow, `--line-strong` ring. |
| Current | 2 px TD Blue ring with a blue dot. |
| In progress | Ring filled as an arc to the share done. |
| Done | `--ok-fill` circle with a white check. |

The task menu, the landing page rows and the header pips all read from it.

## Voice

Speak to "you". Short sentences, plain words, left-aligned text.
No em dashes, no exclamation marks, no emoji, and no "simply", "just" or "easy".

## Do and don't

Do: slate paper, one blue for actions and "you are here", mono for data, hairline rows, navy for the bench. Signal colors stay on navy; a loading dot on paper is slate.
Don't: gradients on text, glass blur, a second accent color, icon tiles above headings, bounce easing, uppercase labels.
