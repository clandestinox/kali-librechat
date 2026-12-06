# LibreChat Deployment

> Respaldo técnico del proyecto, generado el 2026-12-06.

Despliegue de LibreChat, la interfaz multi-LLM de código abierto, con MongoDB, Meilisearch y un bridge personalizado para integraciones. Incluye la configuración `librechat.yaml` y variables de entorno de ejemplo.

## Contenido

- [Arquitectura](#arquitectura)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Requisitos](#requisitos)
- [Despliegue](#despliegue)
- [Variables de entorno](#variables-de-entorno)
- [Operación](#operación)
- [Seguridad y datos excluidos](#seguridad-y-datos-excluidos)

## Arquitectura

| Servicio | Imagen / Build | Puertos | Depende de |
|---|---|---|---|
| `api` | `registry.librechat.ai/danny-avila/librechat-dev:latest` | 3080:3080 | mongodb |
| `mongodb` | `mongo:4.4` | — | — |
| `meilisearch` | `getmeili/meilisearch:v1.35.1` | — | — |

**Características principales**

- Interfaz de chat multi-proveedor
- MongoDB 4.4
- Búsqueda con Meilisearch
- Bridge de integración personalizado

Archivos Compose incluidos: `docker-compose.yml`, `librechat.yaml`.

## Estructura del proyecto

```text
├── bridge/  (1 archivos)
├── images/  (0 archivos)
├── skill/  (0 archivos)
├── .env.example
├── README.md
├── docker-compose.yml
├── librechat.yaml
```

## Requisitos

- Docker Engine 24 o superior
- Docker Compose v2 (`docker compose`)
- Acceso a las imágenes y registros utilizados por los servicios

## Despliegue

```bash
# 1. Preparar variables de entorno
cp .env.example .env
# editar .env con los valores del entorno

# 2. Levantar el stack
docker compose up -d

# 3. Verificar estado y logs
docker compose ps
docker compose logs -f --tail=100
```

## Variables de entorno

Variables declaradas en `.env.example` (los valores fueron removidos por seguridad):

```dotenv
ADMIN_PANEL_SESSION_COOKIE_SECURE=
ADMIN_PANEL_SESSION_SECRET=
ALLOWED_TOOL_USE_PROVIDERS=
ENABLE_RAG=
GID=
HOST=
HTTP_PROXY=
HTTPS_PROXY=
IMAGE_GENERATION=
JWT_SECRET=
MEILI_HOST=
MEILI_MASTER_KEY=
MONGO_URI=
NODE_MAX_OLD_SPACE_SIZE=
NO_PROXY=
PORT=
PROXY=
RAG_API_URL=
RAG_PORT=
SEARCH=
SESSION_SECRET=
UID=
WS_TOKEN=
```

## Operación

```bash
docker compose restart <servicio>   # reiniciar un servicio
docker compose pull && docker compose up -d   # actualizar imágenes
docker compose down                # detener el stack (conserva volúmenes)
```

## Seguridad y datos excluidos

Este repositorio fue preparado como respaldo de código y configuración. Se excluyeron deliberadamente:

- Bases de datos, dumps SQL, archivos SQLite y volúmenes de datos (`volumes/`, `db_data/`, `pgdata/`, etc.).
- Archivos `.env` reales, certificados, claves privadas y material criptográfico.
- Credenciales y secretos embebidos en archivos de configuración; los valores fueron reemplazados por `CHANGE_ME`.
- Directorios de runtime (`data/`, `uploads/`, `logs/`, `storage/`, `node_modules/`, artefactos de build).

Antes de desplegar, completar las variables en `.env` con las credenciales del entorno y rotar cualquier secreto que haya estado expuesto.

## Origen

- **Host:** `10.250.10.21`
- **Ruta original:** `/home/djeldres/ia/librechat`
- **Fecha de respaldo:** 2026-12-06

---
_Respaldo técnico de proyecto interno. Todos los derechos reservados._
