# Trac Compliance — Desafío Técnico

Aplicación full stack para controlar documentos de cumplimiento de subcontratistas, con autenticación y autorización construidas desde cero usando JWT y sesiones revocables en MongoDB.

## Stack

- Frontend: Next.js 15 (React, TypeScript, Tailwind CSS) y Axios.
- Backend: Python 3.12, FastAPI, Uvicorn, pymongo (AsyncMongoClient), PyJWT y argon2-cffi.
- Base de datos: MongoDB 7.
- Contenedores: Docker Compose.

## Cómo levantar el proyecto

Requiere únicamente Docker y Docker Compose:

```bash
docker compose up --build
```

Al levantar:
- MongoDB inicia con healthcheck y volumen persistente.
- El backend corre automáticamente el seed idempotente (`python -m app.seed`: crea índices, 210 subcontratistas, 5.200 documentos y los 2 usuarios) y queda disponible en `http://localhost:8000` (Swagger en `http://localhost:8000/docs`).
- El frontend queda disponible en `http://localhost:3000`.

### Usuarios de prueba

Ambos utilizan la contraseña `MyChallenge2026$1`:

- Admin (`admin@challenge.ai`): acceso a todos los documentos (5.200) y subcontratistas (210).
- Revisor (`revisor@challenge.ai`): acceso restringido a una cartera determinística de 60 subcontratistas (`sub-001` a `sub-060`).

## Decisiones técnicas

### Autenticación y revocación desde cero
- Access Token (JWT de 15 minutos) y Refresh Token (7 días) respaldados por una colección `sessions` en MongoDB. Al iniciar sesión se registra `session_id` (`sid`), `refresh_token_hash` (SHA-256), `revoked_at` y `expires_at`. El JWT lleva el `sid` y se firma con `HS256` (adecuado para un solo backend; en una arquitectura con múltiples microservicios migraría a `RS256`).
- Revocación inmediata en logout: `deps.py` valida la firma y expiración del JWT y además verifica en `sessions` que `revoked_at` sea `null` y `expires_at > now`. Al cerrar sesión, `POST /auth/logout` marca `revoked_at` en el servidor (incluso si el access token acaba de expirar, validando la firma con `verify_exp: False` y usando `refresh_token` como respaldo) y limpia las cookies.
- Rotación de Refresh Token: `POST /auth/refresh` invalida el refresh token anterior sobrescribiendo su hash en MongoDB y emite uno nuevo.
- Cookies `HttpOnly` y `SameSite=Lax` en lugar de `localStorage` para reducir riesgo de robo de tokens por XSS. `access_token` usa `Path=/` y `refresh_token` usa `Path=/auth` para acotar su envío. En producción `COOKIE_SECURE` se configura en `true` para exigir HTTPS.
- Hashing: contraseñas con Argon2id (`argon2-cffi`, con salt automático) y refresh tokens generados con `secrets.token_urlsafe(48)` guardados con SHA-256.
- Sesiones en MongoDB en lugar de Redis: evita levantar un cuarto contenedor innecesario para este alcance; `session_id` indexado responde en < 1 ms y el índice TTL (`expireAfterSeconds=0`) limpia sesiones vencidas en segundo plano. Al tener el acceso a sesiones encapsulado en `deps.py` y `routers/auth.py`, migrar a Redis a futuro sería directo.

### Autorización y alcance por perfil
- La cartera `assigned_subcontractor_ids` del Revisor se lee desde MongoDB y no se embebe en el JWT. Esto evita superar el límite de ~4 KB de las cookies al crecer las carteras y permite que cualquier cambio de permisos aplique de inmediato.
- El alcance se fuerza siempre en el backend mediante `_build_scope_filter`. Si el Revisor intenta filtrar por un subcontratista fuera de su cartera, el backend devuelve 0 resultados.
- Tanto `GET /documents/{folio}` como `PATCH /documents/{folio}/status` devuelven `404 Not Found` (en vez de `403`) para documentos fuera de la cartera del Revisor, evitando confirmar la existencia de folios ajenos.
- En `schemas.py` separé los 4 estados de lectura (`pending`, `approved`, `rejected`, `expired`) de las 2 acciones permitidas al actualizar estado (`approved`, `rejected`).

### MongoDB y rendimiento
- Uso de `pymongo.AsyncMongoClient` nativo (en reemplazo del deprecado `motor`), compartiendo una única instancia de cliente para reutilizar el connection pool.
- Índices compuestos `(subcontractor_id, status)` para consultas filtradas por cartera del Revisor y `(status, subcontractor_id)` para agregaciones globales del Admin, además de índices únicos en `email`, `session_id`, `rut` y `folio`.
- `GET /documents/summary` utiliza `$facet` para calcular total, pendientes y Top 5 en una sola consulta. `GET /documents` aplica `$lookup` contra `subcontractors` después de `$sort`, `$skip` y `$limit` para cruzar únicamente los 20 documentos de la página actual.
- El seed es determinístico (`random.Random(2026)`) e idempotente: parte con los datos de `datos-ejemplo.json`, genera RUTs chilenos válidos (Módulo 11) y no duplica registros al reiniciar contenedores.

### Frontend (Next.js y Axios)
- Interceptor de respuesta en Axios (`src/lib/api.ts`) que captura respuestas `401`, llama a `POST /auth/refresh` y encola peticiones concurrentes (`failedQueue`) para evitar race conditions con la rotación del token. Si el refresh falla, redirige a `/login`.
- Filtros (`status`, `subcontractor_id`) y paginación (`page`) manejados en la URL mediante `useSearchParams` y pasados en `?returnTo=...` al abrir el detalle, conservando el estado exacto al volver tanto con el botón de la app como con el botón Atrás del navegador.

## Qué decidí testear y por qué

Los 9 tests de integración en `backend/tests/` validan contra MongoDB real los flujos críticos de seguridad y negocio:

- `test_auth.py`: emisión de cookies `HttpOnly` sin exponer `password_hash`, mensaje genérico en login fallido, bloqueo `401` sin sesión, revocación inmediata tras logout (reusar tokens copiados antes del logout devuelve `401`) y rotación de refresh token (reusar el anterior devuelve `401`).
- `test_documents.py`: consistencia del alcance entre Admin (5.200 documentos / 210 subcontratistas) y Revisor (solo `sub-001` a `sub-060`), intento de bypass filtrando por un subcontratista ajeno, `404` en detalle y `PATCH` fuera de cartera sin modificar la base de datos, validación `422` ante estados inválidos y actualización del contador de pendientes en `/documents/summary`.

## Qué dejé fuera y qué haría con más tiempo

- Rate limiting en `/auth/login` y detección de reuso de refresh tokens para revocar toda la familia de sesiones ante un posible robo.
- Reemplazar el selector de 210 subcontratistas por un combobox con búsqueda por nombre o RUT y agregar búsqueda directa por folio.
- Guardar el historial completo de cambios de estado en una colección de eventos en lugar de solo el último `updated_by` y `updated_at`.
- Migrar la colección `sessions` a Redis si aumentara el volumen de usuarios concurrentes.
- Agregar tests E2E en frontend con Playwright y un flujo de CI en GitHub Actions para ejecutar `pytest` y `next build` en cada push.
