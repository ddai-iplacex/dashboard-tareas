---
name: Pendientes
description: Checklist de trabajo con la marca Iplacex, donde cada paso es un cuadro del isotipo que se va llenando.
colors:
  fondo: "#FFFFFF"
  tinta: "#000000"
  navy: "#000080"
  azul: "#0000FF"
  vinculo: "#0000CC"
  davy: "#575757"
  plata: "#CDCDCD"
  platino: "#EBEBEB"
  parte: "#DDE0F7"
  seleccion: "#F4F5FD"
  burdeo: "#67000D"
  noche: "#06092D"
  cielo: "#3694E8"
typography:
  display: { fontFamily: "Montserrat, Arial, sans-serif", fontSize: "27px", fontWeight: 800, lineHeight: 1.2 }
  title: { fontFamily: "Montserrat, Arial, sans-serif", fontSize: "17px", fontWeight: 700, lineHeight: 1.3 }
  body: { fontFamily: "Montserrat, Arial, sans-serif", fontSize: "15px", fontWeight: 400, lineHeight: 1.5, fontFeature: "tnum" }
  label: { fontFamily: "Montserrat, Arial, sans-serif", fontSize: "13px", fontWeight: 700, letterSpacing: "0.08em" }
rounded:
  none: "0"
  control: "8px"
spacing: { xs: "8px", sm: "13px", md: "21px", lg: "34px", xl: "55px" }
---

# Design System: Pendientes

## Overview
The interface applies the *Lineamientos de marca e identidad* of Iplacex (2026), as distilled in the `presentaciones-marca-iplacex` skill, to a daily work tool: light ground, navy and blue, Montserrat, Fibonacci spacing, golden-ratio columns, no shadows, no animation.

**Signature: the isotype square is the unit of progress.** The 3x3 grid of the logo becomes the checkbox, the per-row progress (one small square per step) and every legend. A task fills up square by square.

## Colors
- **Navy** `#000080`: titles, table headers, current view, done steps, on-time status.
- **Azul** `#0000FF`: the primary action (Actualizar), due today or within 3 days, focus ring. **Vínculo** `#0000CC` for section labels and links.
- **Parte** `#DDE0F7` (navy tint): "looks done, to confirm", waiting on someone, hover.
- **Burdeo** `#67000D`: overdue only.
- **Davy** `#575757` secondary text; **plata** `#CDCDCD` and **platino** `#EBEBEB` rules.
- **Dark mode** (follows the system) uses the brand's dark variant: noche `#06092D` ground, cielo `#3694E8` accent, white marks. Burdeo is unreadable on noche, so overdue becomes `#FF9C94`, the brand's coral for dark grounds.

Turquoise and coral keep their brand meaning (a figure against its reference) and are not used for status.

## Typography
Montserrat only (variable, self-hosted, OFL). Scale 13 · 15 · 17 · 27 px; nothing below 13 px. ExtraBold for the view title and product name, Bold for section titles and labels, SemiBold for item titles.

## Layout
68px header; three columns (233px views, fluid list, 321px people and projects), 200/272px below 1400px. Below 1100px the right column moves under the list; below 760px views become a strip and rows stack.

Lists share one grid: date, title with folio and next step, progress, status. Rows expand in place, one at a time: checklist and note on the left, sources and files on the right (1.618 : 1), actions at the bottom.

## Components
- **Checkbox and progress squares.** Done: filled navy. Looks done: navy tint with dashed blue border. Missing: empty with navy border. The brand's states *sí · en parte · falta*.
- **Status.** Word plus square; form changes too: filled, tinted, dashed (no deadline), line (discarded).
- **Suggestion.** Under a step the AI thinks is done: what the message shows, "Sí, está hecho", "No, falta" and the link to the message. The AI never ticks a step.
- **Narrated summary.** Tinted block with a blue top rule at the start of Hoy: the conclusion as headline, then three acts with their label on the left. Folios are links to the task. Collapsible down to the headline; the choice is remembered.
- **Completion.** When the last step is ticked, a navy outlined box offers "Cerrar tarea".
- **Buttons.** Navy outline by default; one blue primary in the header; solid navy only to close a completed task. 8px radius. Tables, panels and squares have no radius.
- **Toast.** Every reversible action offers "Deshacer".

## Do's and Don'ts
- **Do** keep burdeo for lateness and blue for what is due.
- **Do** keep the logo at 150px or wider, never recoloured; white version on dark.
- **Don't** add shadows, gradients, decorative icons or motion.
- **Don't** mark anything as done on the user's behalf.
