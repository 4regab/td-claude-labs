# Tutorials Dojo brand, as used in the labs

Source: tutorialsdojo.com and portal.tutorialsdojo.com (logo, favicon, theme CSS), read on the day the labs were built. Tokens live in `shared/lab-ui/tokens.css`. Use the tokens. Do not copy hex values into a lab page.

## Logo

| File | Use |
|---|---|
| `td-logo-blue.png` (180 x 60, transparent) | The logo with the name. Top bar of every lab and the landing page, on white. Show it at 34 to 36 px high. |
| `td-mark-black.png` | The black "TD" mark in the hand-drawn circle. For dark surfaces or one-color print. |
| `favicon-32.png`, `icon-192.png`, `icon-270.png`, `apple-touch-icon.png` | The site favicon set. Every page links `favicon-32.png` and `apple-touch-icon.png`, so the browser never asks for `/favicon.ico` (no 404). |

Do:
- Keep clear space around the logo of at least the height of the "T". Put it on white or the warm background `--bg`.
- Link it to the lab index.

Don't:
- Do not recolor, stretch, add a shadow or put it on a busy or mid-blue background.
- Do not redraw it as text or an icon font. The old "TD" square placeholder is gone.
- Do not show it smaller than 24 px high.

The official files are PNG. There is no SVG on the sites. If Tutorials Dojo supplies an SVG, replace `td-logo-blue.png` and keep the file name.

## Colors

| Token | Hex | Use |
|---|---|---|
| `--td-blue` | `#1A98FC` | The logo blue. Fills, the current-task ring, large shapes. Not for text (3.0:1 on white). |
| `--td-blue-600` | `#0B6FC2` | Primary buttons and links with white text (5.2:1). |
| `--td-blue-700` | `#0A62AC` | Hover state (6.3:1). |
| `--td-orange` | `#F09A3E` | The Tutorials Dojo site accent. Progress, the "type here" marker, the caret. Use ink text on it. |
| `--td-orange-700` | `#A85A05` | Orange text on white (5.1:1). |
| `--ink-900` / `--ink-700` | `#1F2633` / `#333C4E` | Headings and body. `#333C4E` is the site heading color. |
| `--ink-500` | `#5B6577` | Secondary text (5.9:1 on white). |
| `--bg`, `--sunken`, `--line` | `#FAF9F8`, `#F2F1F0`, `#E7E4E2` | The warm neutrals from the site. |
| `--ok`, `--bad` | `#1B7A3A`, `#B83A18` | Pass and fail text (5.4:1 and 5.7:1 on white). |
| `--dk-1` and friends | `#1B2230`, `#151B27`, `#232C3D` | The editor and terminal. Orange caret, blue selection. |

Text pairs in `tokens.css` are checked for WCAG AA (4.5:1). Never put `--td-blue` or `--td-orange` text on white.

## Type

| Role | Font | Notes |
|---|---|---|
| UI and body | Plus Jakarta Sans 400 to 800 | The site uses it for navigation. Self-hosted in `fonts/`, so it works offline. |
| Headings | Roboto Slab 600 to 700 | The site heading font (H1 to H3 at weight 700). Titles, task names, big numbers. |
| Code | JetBrains Mono 400 to 600 | Editor, terminal, inline code. |

The site body font is Open Sans. The labs use Plus Jakarta Sans for the interface because it reads better at small sizes. The fonts above are the latin subset only.

Scale: 12, 13, 15, 17 px for the interface. Fluid `--fs-xl` (20 to 26 px) for task titles and `--fs-2xl` (28 to 48 px) for page titles.

## Shape, depth, space, motion

- Radius: 6, 10 and 16 px. A card inside a card takes the outer radius minus its padding.
- Shadow: layered and low (`--shadow-1`, `--shadow-2`). Borders mark structure. Shadows mark lift.
- Space: 4 px steps (`--s-1` to `--s-8`).
- Motion: 120 to 240 ms, `--ease-out`. Only `transform` and `opacity`. Nothing animates on keyboard shortcuts. Everything stops under `prefers-reduced-motion`.

## Do and don't

Do: warm white pages, one blue for actions, orange for "look here", slab headings, plain sentences, left-aligned text.
Don't: gradients on text, glass blur, dark mode with neon, purple, a second accent color, icon tiles above headings, bounce easing.
