# Design

Minimal, black and white, with pictures doing the work that text and boxes would otherwise do.

| Role | Dark (default) | Light |
|---|---|---|
| Background | `#0c0c0c` | `#fff` |
| Text, main button | `#fff` | `#0c0c0c` |
| Quiet text | `#a3a3a3` | `#5e5e5e` |
| Fields, buttons | `#1d1d1d` | `#f0f0f0` |
| Field borders | `#777` | `#858585` |

The switch saves the choice in `localStorage`, and `web/theme.js` applies it before the page is drawn. All colours are variables at the top of `web/style.css`.

## Pictures

- **Video thumbnails** are the main visual. They are grey, and turn to full colour when pointed at. Each one is saved next to its video in `data/videos/`. Uploaded files show the app's mark instead.
- **Drawings** are in `web/art/`, one per moment: start, waiting, no summary yet. They are white line art, and light mode inverts them.
- **Icons** are Phosphor, kept in `web/index.html`. Use one only where it helps people find an action.

## Rules

- No other colours, shadows, panels or gradients. Errors use a border and bold text.
- One font, Schibsted Grotesk, in `web/fonts/`.
- One filled button per view.
- Keep text short. Do not add a second drawing to a page.
- Text contrast is at least 4.5:1, and field borders at least 3:1.
- No outside files. The page's security rule blocks them.
