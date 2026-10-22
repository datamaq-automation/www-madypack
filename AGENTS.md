# AGENTS.md

Guía para agentes que trabajan en este repo.

## Arquitectura

- `frontend/`: onepage estática (HTML con CSS/JS inline, más `assets/`). Sin build.
  Copia exacta del hosting; los cambios se hacen acá y después se suben al hosting.
- `backend/`: FastAPI. Capas `domain/`, `application/`, `adapters/`, `infrastructure/`.
  Sin Jinja2. Pendiente de implementación; la propuesta está en `docs/contrato-api.md`.
- `docs/referencia/enviar.php`: formulario PHP actual. Solo lectura, no se modifica.

## Comandos

- Frontend: no hay build. Para probar, abrir `frontend/index.html` o servir la carpeta con cualquier servidor estático.
- Backend: pendiente (se definirá al implementarlo).

## Tests

- Frontend: sin suite de tests todavía.
- Backend: pytest, pendiente.

## Reglas de trabajo

- Commits atómicos: un cambio con un propósito, que pase sus tests por sí solo.
- Mensajes en español, formato `tipo(ámbito): descripción`.
- Nunca subir `datos/` ni `cgi-bin/` (datos personales de clientes y scripts del hosting). Ya están en `.gitignore`.
- No hacer push, no crear remotos y no tocar el VPS sin aprobación del dueño.
