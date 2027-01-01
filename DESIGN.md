# Design

Black, white and grey. One column. Only what the task needs.

| Role | Dark (default) | Light |
|---|---|---|
| Background | `#000` | `#fff` |
| Text, main button | `#fff` | `#000` |
| Quiet text | `#a6a6a6` | `#5c5c5c` |
| Dividing lines | `#2e2e2e` | `#dedede` |
| Control borders | `#757575` | `#858585` |

The switch saves the choice in `localStorage`, and `web/theme.js` applies it before the page is drawn. All colours are variables at the top of `web/style.css`.

## Rules

- No other colours, icons, shadows or panels. Errors use a border and bold text.
- One font, Schibsted Grotesk, in `web/fonts/` under the SIL Open Font License.
- One filled button per view. Everything else is an outline or a plain link.
- Show the result first: idea file, then transcript.
- Text contrast is at least 4.5:1, and control borders at least 3:1.
- No outside fonts, scripts or images. The page's security rule blocks them.
