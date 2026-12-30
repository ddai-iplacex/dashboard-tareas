# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Local web app: a Python standard-library HTTP server (`app/servidor.py`) serves a hand-built HTML/CSS/JS interface and a JSON API on `localhost`. Distribution: code only, in the GitHub repository `ddai-iplacex/dashboard-tareas`, with an installer (`instalar.bat`); data never leaves each computer. Optionally the user publishes a read-only copy of the same interface to GitHub Pages (`app/publicar.py`), refreshed on every update: data encrypted with AES-256-GCM under a password the user picks. A guessable password makes the page effectively public, so personal data never leaves: names, contacts, national IDs and chat links are masked, and items with sensitive information about a person are left out. The rest is complete, except items marked private.

## Users

One professional in an institutional analysis office (Subdirección de Análisis Institucional) of a higher-education institution in Chile. Uses it on a notebook in changing places (office, home, meetings), at different moments of the day, to know what is pending across email, Teams and calendar and to act on it.

## Product Purpose

Turn scattered requests, commitments and decisions buried in Outlook, Teams chats, channels and calendar into one living to-do: what to do today and in which order, what is due or overdue, what changed since the last look, who owes whom an answer, and how each project stands. For every item it shows where the information lives (direct link to the message or file), how a resolved item was resolved (with evidence), and how to execute an open one (a checklist the user ticks, or an exported prompt for an AI agent). Success: the user trusts it enough to stop re-reading the inbox to find pending work.

## Positioning

It reads the user's own Outlook and Teams locally, with no admin permissions, and an AI distinguishes requests to the user, commitments the user made, things the user is waiting on, and decisions worth remembering, linking every claim to the source message. Generic to-do apps start empty; this one starts from the conversations.

## Operating Context

- Sources: Outlook classic (inbox, sent, calendar) via COM; Teams web via a dedicated Chrome profile reading Teams' local IndexedDB.
- AI: `omp -p` (headless) extracts and merges items in batches; a daily plan is generated after each update. First full load takes about 20 minutes; incremental updates take seconds to a few minutes.
- Projects map to OneDrive folders: "1. Información General", "2. Desarrollo Institucional", "3. Análisis", "4. Gestión de Dirección", plus "Sin clasificar".
- Item kinds: tarea (task) and consideración (a decision, criterion or fact to remember). States: pendiente, esperando (waiting on someone else), resuelto, descartado. Priority: alta, media, baja. Optional deadline (plazo).
- Checklist: every task has steps proposed by the AI. The user ticks, edits, adds and removes them; when a message proves a step was done, the AI suggests it with that message and the user confirms or rejects. Ticking the last one offers to close the task. A consideración has a single box, "Revisada".
- Narrated summary: opens "Hoy" with a headline and three acts (done in the last 14 days, what comes next, what is stuck). Serious storytelling with evidence: figures are computed by the program, every claim cites a task folio, an unknown folio invalidates the text, and people are never named.
- User actions: close, waiting, discard, reopen, postpone to a date, add a note (the AI reads it on the next update), open the source in Outlook or Teams, open a project folder, send the item, or the whole summary, as a prompt to an omp session already open in Tern (local, idle, Anthropic model only) or to a new one, or copy the prompt.
- Typical volume: ~70 items (≈20 open tasks, ≈35 considerations), ~900 source messages over 30 days.

## Capabilities and Constraints

- Spanish (Chile) interface and copy.
- Runs only on Windows with Outlook classic and Chrome installed; localhost only.
- Read-only toward Outlook and Teams: never sends, moves or deletes messages.
- Data stays on the computer (`datos/`); nothing is uploaded except message text sent to the AI engine and, if activated, the encrypted page. Publishing is blocked when the name review cannot run or the final check finds personal data.
- A password page guards the interface and every data endpoint. Its hash lives in `datos/clave.json`, never in the repository; it does not encrypt `datos/`.
- The AI models are pinned in `config.toml` (`modelo_ia`, `modelo_omp`), so institutional content never goes to whatever model `omp` has by default.
- User changes, checklist included, live in `manual.json` and always override AI output; items with new activity after a manual change are flagged for review.

## Brand Commitments

Iplacex brand (Lineamientos de marca e identidad, 2026): see DESIGN.md.

## Evidence on Hand

Real local data in `datos/` (tasks, sources, daily plan). Never copy it into design artifacts, screenshots for sharing, or the repository; demos and comps use synthetic, clearly fictional content.

## Product Principles

1. The source is always one click away: every item says where its information lives.
2. Today first: what to do now and what is due leads; everything else is a layer below.
3. The user's decision wins over the AI's, visibly.
4. Show change: what is new, what got resolved and who owes whom since the last look.
5. Privacy by default: institutional data leaves the computer only encrypted and at the user's request; people's names never do.

## Accessibility & Inclusion

Keyboard operable, WCAG AA contrast, follows the system light/dark preference (used under varying light on a notebook), works at 1280–1600 px wide.
