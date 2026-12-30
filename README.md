# Dashboard de pendientes

Lee tu Outlook clásico (correo, enviados, calendario) y Teams web en tu propio computador, detecta con IA lo que tienes pendiente, lo que esperas de otros y las decisiones importantes, y lo muestra como una lista del día. Cada tarea se despliega con su checklist de pasos, los enlaces a los mensajes de origen y los archivos mencionados.

Los datos (`datos/`, `exportes/`) quedan solo en el computador y nunca se suben al repositorio. La única salida es la [página web](#página-web), si la activas: cifrada y sin nombres de personas.

## Requisitos

- Windows con **Outlook clásico** y **Google Chrome**.
- **Python 3.11+** (`py` en el PATH).
- **omp** instalado y con sesión iniciada en Anthropic (los modelos se fijan en `config.toml`).

## Instalar en un computador

```powershell
git clone https://github.com/ddai-iplacex/dashboard-tareas.git "$env:LOCALAPPDATA\DashboardPendientes"
cd "$env:LOCALAPPDATA\DashboardPendientes"
.\instalar.bat
.\iniciar_sesion_teams.bat
```

`instalar.bat` crea el entorno de Python, instala dependencias, revisa los requisitos, te pide crear la contraseña del dashboard y deja dos accesos directos en el Escritorio: **Mis pendientes** y **Mis pendientes - reconectar Teams**.

## Uso

Abre **Mis pendientes** y presiona **Actualizar**. La primera carga revisa 30 días (unos 20 minutos); las siguientes, segundos. Ajustes en `config.toml` (proyectos, días de historial, exclusiones, modelo de IA).

### Resumen

**Hoy** abre con un resumen narrado: lo realizado en los últimos 14 días, lo que sigue y lo pendiente (atrasos y respuestas que esperas de otros). Cada afirmación cita el folio de la tarea; haz clic para abrirla. Se reescribe al actualizar si hubo mensajes nuevos, si marcaste algo o si cambió el día.

### Resolver con omp

Cada tarea, y también el resumen general, tiene un botón **Resolver con omp** que prepara un prompt con todo el contexto. La primera vez eliges a cuál de tus sesiones de omp abiertas en **Tern** enviarlo; después el botón va directo a esa mientras siga disponible. Solo se ofrecen sesiones de este equipo, libres y con modelo de Anthropic. También puedes abrir una sesión nueva o usar **Copiar prompt** para pegarlo donde quieras.

En la página web el botón abre esa misma tarea en el dashboard de tu computador, con el prompt listo: eliges la sesión y presionas **Enviar a omp**. Funciona solo en el equipo donde tienes el dashboard abierto.

### Página web

En **Página web › Ver y publicar** puedes publicar este mismo dashboard en GitHub Pages para abrirlo desde cualquier parte. Desde entonces se actualiza cada vez que presionas **Actualizar** y cuando llegan cambios hechos en la página.

- **Contraseña:** la eliges en ese panel y se guarda solo en tu equipo. Los datos van cifrados con ella (AES-256), pero cualquiera puede descargarlos y probar claves: si es fácil de adivinar, la página es en la práctica pública.
- **Qué sale:** todo lo que muestra el dashboard: resumen, plan, checklist, notas, fuentes y archivos.
- **Datos personales:** las personas aparecen por su cargo, según el directorio de Outlook; el panel deja escribir el de quienes no están y, sin cargo, salen como «una persona». Se ocultan correos, teléfonos, RUT y enlaces a chats o carpetas personales. Quedan fuera las tareas con información sensible de una persona, como salud, remuneración o sanciones; el panel dice cuáles. Una revisión con IA hace ambas cosas en los textos nuevos; si no puede, o si el control final encuentra algo, no se publica.
- **Privadas:** con **Hacer privada**, una tarea no sale en la página, el resumen ni el plan.
- **Para cambiar la contraseña,** escríbela en el panel y publica de nuevo. «Dejar de publicar» quita los datos.

La primera vez, activa Pages en GitHub si no se activó solo: *Settings › Pages › Deploy from a branch › gh-pages*. Requiere git con sesión iniciada en GitHub.

#### Editar desde la página

La contraseña permite mirar. Para modificar hace falta una **llave de edición**, un token de GitHub que se activa una vez en cada navegador:

1. En la página, presiona **Editar › Crea la llave en GitHub**. Elige *Only select repositories*, marca solo `dashboard-tareas` y genera la llave.
2. Pégala en la página y presiona **Activar**.

Después marca pasos, cierra o pospón tareas, agrega pasos y notas, y presiona **Guardar cambios**. Los estados, plazos y casillas se ven de inmediato. Los textos nuevos los ven los demás cuando tu equipo los recibe, les quita los nombres y vuelve a publicar: tarda unos minutos con el dashboard abierto. Viajan sellados por la rama `cambios` de este repositorio y solo ese equipo puede leerlos.

La llave queda en el navegador y permite modificar todo este repositorio, incluidos el código y la página: no la actives en equipos compartidos. Si la pierdes o sospechas de ella, elimínala de inmediato en GitHub (*Settings › Developer settings › Fine-grained tokens*).

### Contraseña

El dashboard la pide al abrirlo y otra vez cuando cierras el navegador o la app. Cada computador tiene la suya: se guarda cifrada en `datos/`, nunca en el repositorio. Para cambiarla, o si la olvidaste, ejecuta `cambiar_clave.bat`. Evita que otra persona abra el dashboard en tu equipo; no cifra los archivos de `datos/`, que dependen de tu sesión de Windows.

### Checklist

- Marca, edita, agrega o quita pasos: tus cambios mandan y ninguna actualización los borra.
- Si un mensaje muestra que un paso ya se hizo, aparece como **Parece hecho** con el enlace. Tú confirmas.
- Al marcar el último paso, la app ofrece cerrar la tarea. Las consideraciones tienen una sola casilla: **Revisada**.

## Actualizar el código

```powershell
cd "$env:LOCALAPPDATA\DashboardPendientes"
git pull
.\instalar.bat
```
