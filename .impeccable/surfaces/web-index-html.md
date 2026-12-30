---
version: 2
slug: "web-index-html"
primary_target: "web/index.html"
related_targets: ["app/servidor.py"]
---

Scope: the whole dashboard UI (web/index.html, web/app.css, web/app.js) served by app/servidor.py.
Mode: operate.
Audience and job: one analyst in an institutional analysis office, on a notebook in changing places, deciding what to do now and ticking it off.
Constraints: Spanish (Chile), localhost only, keyboard operable, light/dark follows the system, 1280-1600 px wide, no data leaves the PC.

## Direction contract

THESIS: A work checklist in the Iplacex brand. The isotype's square is the unit of progress: checkbox, per-row progress and legend. Replaces the earlier "Tablero de salidas" at the user's request.

OWN-WORLD: See DESIGN.md. White ground, navy table headers, blue for what is due, burdeo only for overdue, Montserrat, no shadows or motion.

STORY: The visitor sees what is due and how far along each task is, expands a row in place, ticks steps, confirms what the AI thinks is done, opens the source message, and closes the task.

FIRST VIEWPORT: Header with logo, last update, search and Actualizar; views and projects on the left; today's list with progress squares; who owes whom and project bars on the right.
