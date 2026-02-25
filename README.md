# Clawd Workspace (Clawdbot)

Este repo es el **workspace** de Clawdbot: el lugar donde vive el agente ("Bill"), sus notas de continuidad (memoria), skills instaladas, y cualquier proyecto/automatización que se ejecute desde el bot.

> TL;DR: Mensajes entran por un canal (p.ej. Telegram) → Gateway los enruta a la sesión del agente → el agente usa herramientas (files, exec, cron, etc.) → responde por el mismo canal.

---

## 1) Componentes del sistema

### 1.1 Gateway (daemon)
El **Gateway** es el servicio que mantiene Clawdbot corriendo, conectado a los canales (Telegram/Signal/etc.) y a los “tools” del runtime.

Responsabilidades típicas:
- Recibir mensajes entrantes del canal.
- Abrir/continuar sesiones del agente.
- Exponer herramientas seguras (leer/escribir archivos, ejecutar comandos, cron, etc.).
- Persistir el estado de sesión / storage del canal (ej. Telegram) en `memory/`.

Comandos útiles (CLI):
- `clawdbot gateway status`
- `clawdbot gateway restart`

### 1.2 Agente (Bill)
El agente es el “cerebro” conversacional:
- Decide qué hacer con cada mensaje.
- Puede operar dentro del workspace (`C:\Users\svmal\clawd`).
- Puede crear/editar archivos para persistencia.
- Puede ejecutar automatizaciones con herramientas.

### 1.3 Herramientas (Tools)
El agente tiene herramientas, por ejemplo:
- **read / write / edit**: manejo de archivos del repo.
- **exec / process**: ejecución de comandos y control de procesos en background.
- **cron**: recordatorios/tareas programadas.
- **message**: enviar mensajes al canal.
- **memory_search / memory_get**: consulta de memoria a largo plazo.

### 1.4 Skills
Las **skills** son “manuales + convenciones” para tareas específicas (p.ej. GitHub con `gh`, Slack, BlueBubbles, etc.).

Regla interna: antes de actuar, el agente busca si hay una skill claramente aplicable y sigue sus instrucciones.

---

## 2) Estructura del repo (archivos clave)

### Identidad y estilo
- `SOUL.md`: personalidad/tono y reglas de comportamiento.
- `IDENTITY.md`: identidad del agente (nombre, vibe, etc.).
- `USER.md`: perfil operativo del usuario (Sandro) y preferencias.

### Memoria / continuidad
- `MEMORY.md`: memoria a largo plazo (curada). **Solo se usa en sesión principal**.
- `memory/YYYY-MM-DD.md`: notas diarias (raw log / bitácora).
- `memory/telegram/`: storage del canal de Telegram (si aplica).

### Operación
- `HEARTBEAT.md`: checklist para heartbeats (si está vacío/comentado, el heartbeat se considera deshabilitado).
- `TOOLS.md`: notas locales del entorno (cámaras, voces TTS, hosts, etc.).
- `AGENTS.md`: reglas de trabajo en el workspace.

---

## 3) Flujo de mensajes (end-to-end)

1. **Entrada**: llega un mensaje por Telegram (u otro canal).
2. **Enrutamiento**: el Gateway identifica la sesión del usuario y la entrega al agente.
3. **Planificación**: el agente decide si responder directo o usar herramientas.
4. **Acciones** (opcional):
   - leer/escribir archivos
   - ejecutar comandos
   - crear un cron
   - consultar memoria
5. **Respuesta**: el agente envía la respuesta por el mismo canal.

Notas:
- Para envíos proactivos (sin que haya mensaje entrante), se usa `cron` o `message`.
- En grupos, el agente aplica reglas de “no dominar la conversación”.

---

## 4) Cron y recordatorios

Para tareas exactas en el tiempo ("en 20 min", "lunes 9am"), se usa **cron**.

Buenas prácticas:
- El texto del evento debe sonar como un recordatorio completo cuando dispare.
- Incluir contexto si ayuda (qué estabas haciendo y qué querías recordar).

---

## 5) Heartbeats

Los **heartbeats** son polls periódicos del sistema para que el agente haga checks.

En este workspace, `HEARTBEAT.md` indica que el usuario pidió **no más notificaciones**, así que está deshabilitado salvo que se reintroduzcan tareas ahí.

---

## 6) Git / GitHub (operación)

Este repo normalmente se versiona con Git.

Recomendaciones:
- No subir `node_modules/` (ya está en `.gitignore`).
- Evitar archivos gigantes en commits; si son necesarios, usar releases, artefactos, o Git LFS.

Si alguna vez un `git push` falla con `RPC failed; HTTP 500`, suele ser por:
- payload demasiado grande (pack enorme)
- timeouts del lado del servidor
- proxies / red inestable

Mitigaciones comunes:
- remover archivos pesados del tracking (`git rm --cached -r node_modules`)
- reducir el pack (limpiar historia si se llegó a commitear algo pesado)
- activar Git LFS para binarios grandes

---

## 7) Seguridad y límites

- Tokens, sesiones y secretos deben quedar fuera del repo (carpeta `secrets/`, `*.session`, etc.).
- `MEMORY.md` puede contener contexto personal: tratarlo como confidencial.
- Para acciones externas (mensajería proactiva, cambios de config global, etc.) se evita actuar sin intención explícita del usuario.

---

## 8) Cómo trabajar en este repo (guía rápida)

1. Editar archivos de operación (`SOUL.md`, `USER.md`, `TOOLS.md`, `HEARTBEAT.md`) según necesidad.
2. Para features/automatizaciones:
   - crear scripts en el repo
   - documentarlos en este README
   - versionar cambios con commits pequeños
3. Mantener `memory/` como bitácora y promover a `MEMORY.md` solo lo importante.

---

## 9) Troubleshooting (rápido)

### Push a GitHub falla por tamaño
- Confirmar qué archivos grandes quedaron trackeados.
- Sacarlos del índice y/o limpiar historia si ya quedaron en commits.

### El bot no responde
- `clawdbot gateway status`
- revisar logs del gateway
- reiniciar: `clawdbot gateway restart`

---

## License
Pendiente (definir según el objetivo del repo).
