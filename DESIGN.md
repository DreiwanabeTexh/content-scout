# Design

Content Scout looks like a Filipino class report: a green chalkboard, white pad paper and coloured cartolina dividers. Everything except the dividers stays plain, so the transcript and the download button stand out.

## Themes

Dark is the default. The switch saves the choice in `localStorage`, and `web/theme.js` applies it before the page is drawn. All colours are variables at the top of `web/style.css`.

| Role | Dark (chalkboard) | Light (cartolina and pad paper) |
|---|---|---|
| Page, side rail, sheet | `#1c3a33` `#142c27` `#234840` | `#cfe4f4` `#b9d6ec` `#ffffff` |
| Text, quiet text | `#f1f5ec` `#b3cbc0` | `#1a2b52` `#47587c` |
| Main action | yellow `#ffd84a` | ballpen blue `#2145ad` |
| Highlighter | `#ffd84a` | `#ffe45c` |

Divider colours, the same in both themes: `#f59bbd` `#8ccbf0` `#ffd84a` `#f8a96b` `#a5dc9b`.

## Type

- Gabarito: headings, labels and buttons.
- Andika: everything that is read. It was drawn for new readers, so its letters are easy to tell apart.
- Both are in `web/fonts/` under the SIL Open Font License.

## Rules

- The divider tabs are the one decorative idea. The open divider's colour runs along the top of its sheet. Do not use these colours elsewhere, apart from the yellow action, the highlighter and the icon.
- One filled button per view. Other buttons have an outline, and small actions are links.
- The download button stays in view on a wide screen.
- Text contrast is at least 4.5:1, and control borders at least 3:1.
- Motion only answers an action or shows progress, and stops when the system asks for reduced motion.
- No outside fonts, scripts or images. The page's security rule blocks them.
