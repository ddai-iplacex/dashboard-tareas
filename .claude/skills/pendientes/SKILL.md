---
name: pendientes
description: Consultar y trabajar los pendientes del dashboard (correo, Teams, calendario). Usar cuando el usuario pregunte qué tiene pendiente, dónde está la información de un tema, cómo se resolvió algo, o pida ayuda para ejecutar un pendiente.
---

# Pendientes del dashboard

Datos locales (carpeta `datos/` junto a este proyecto; nunca los copies fuera del equipo):

- `datos/tareas.json`: pendientes generados por la IA. Campos: `titulo`, `descripcion`, `tipo` (tarea | consideracion), `estado`, `prioridad`, `plazo`, `proyecto`, `origen` y `evidencia` (mensajes con `enlace`, `de`, `fecha`), `referencias`, `pasos` (`id`, `texto`), `sugerencias` (por id de paso: mensaje que sugiere que ya se hizo), `resolucion`, `hilos`.
- `datos/manual.json`: cambios del usuario por id de tarea (`estado`, `nota`, `posponer_hasta`, y `pasos` con lo que marcó, editó, agregó o quitó del checklist). **Siempre prevalecen** sobre `tareas.json`; `estado.efectiva()` en `app/estado.py` devuelve la tarea ya combinada.
- `datos/fuentes.json`: mensajes normalizados por id (`texto`, `de`, `fecha`, `enlace`, `hilo`, `adjuntos`).
- `datos/resumen.md`: plan del día. `datos/relato.json`: resumen narrado (`titular`, `realizado`, `por_realizar`, `pendiente`), con folios P-014 que corresponden al campo `folio`.

Fuentes: Outlook clásico de este equipo (enlaces `outlook:<EntryID>`) y Teams web leído con el perfil de Chrome de la app (`datos/perfil_teams`). Para buscar correos más allá de lo descargado, usa Outlook por COM desde Python (`.venv\Scripts\python.exe`, módulo `app/outlook_local.py`); para abrir un correo: `outlook_local.abrir(entry_id)`.

## Cómo responder

- "¿Qué tengo pendiente?": combina `tareas.json` con `manual.json`, filtra estados pendiente/esperando y no pospuestos, ordena por plazo y prioridad. Da título, plazo, quién lo pide y el enlace de origen.
- "¿Dónde está la información de X?": busca en `tareas.json` (`origen`, `referencias`) y `fuentes.json`; si no aparece, busca en Outlook (filtra `Items` por asunto o remitente). Entrega enlaces de Teams, el asunto y fecha del correo, y rutas en la carpeta de proyectos.
- "¿Cómo se resolvió X?": usa `resolucion` y `evidencia`; cita los mensajes que lo prueban.
- "Ayúdame con X": lee los mensajes de origen completos (`fuentes.json` o el cuerpo del correo en Outlook), propone el plan y redacta el texto de respuesta en el chat. **Nunca envíes correos ni mensajes**: el usuario los envía.
- Para refrescar los datos: `.venv\Scripts\python.exe app\actualizar.py` (si Teams falla por sesión, `iniciar_sesion_teams.bat`).
- Para marcar algo como hecho por pedido del usuario, edita `datos/manual.json` (`{"<id>": {"estado": "resuelto", "fecha": "<ISO UTC>"}}`), nunca `tareas.json`.

## Privacidad

No incluyas en respuestas datos personales o sensibles de colaboradores, estudiantes o docentes (RUT, notas, salud, datos de contacto personales) más allá de lo estrictamente necesario: refiérete al mensaje de origen.
