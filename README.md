# SimpleCMS v2 — Core API (`simplecms-v2-api`)

API RESTful principal de administración del CMS construida con **FastAPI**, **SQLAlchemy 2.0**, **PostgreSQL (Neon)** y **Gunicorn + Uvicorn workers** en contenedor OCI multi-stage.

## Arquitectura de Repositorios

- **API (`simplecms-v2-api`)**: `https://github.com/253449-code/simplecms-v2-api`
- **Backend Microservicios (`simplecms-v2-backend`)**: `https://github.com/253449-code/simplecms-v2-backend`
- **Frontend & Sitios Estáticos (`simplecms-v2-frontend`)**: `https://github.com/253449-code/simplecms-v2-frontend`

## Características clave

- Autenticación **JWT** y control de permisos por rol (`admin`, `editor`, `lector`).
- CRUD completo de **Publicaciones** (`BORRADOR`, `PUBLICADO`, `ARCHIVADO`), **Secciones Landing** y **Usuarios**.
- **Reglas HTTP estrictas**:
  - `DELETE /api/v1/posts/{id}` en estado `BORRADOR` -> `204 No Content`.
  - `DELETE /api/v1/posts/{id}` en estado `PUBLICADO` o `ARCHIVADO` -> `409 Conflict`.
  - Cabecera `Idempotency-Key` soportada y validada en creaciones y actualizaciones críticas.
- **CORS estricto** restringido al origen público de `cms-admin-console`.
- Integración automática con `ssg-page-builder` al publicar o actualizar contenido.
- Documentación OpenAPI / Swagger activa en `/docs`.

## Credenciales de prueba por rol

| Rol | Correo | Contraseña | Permisos |
|---|---|---|---|
| Administrador | `admin@simplecms.mx` | `Admin123!` | Control total (publicar, archivar, eliminar borradores, editar secciones, gestionar usuarios) |
| Editor | `editor@simplecms.mx` | `Editor123!` | Crear y editar publicaciones en estado `BORRADOR` |
| Lector | `lector@simplecms.mx` | `Lector123!` | Lectura de contenido publicado |

## Enlaces en producción

> *Se actualizarán con las URLs HTTPS en vivo tras completar el despliegue en Neon / Render / Vercel.*

## Ejecución local con Docker Compose

```bash
cp .env.example .env
docker compose up --build
```
