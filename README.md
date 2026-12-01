# Subscription Tracker

Una aplicación web para organizar suscripciones, consultar el gasto mensual
estimado y mantener a la vista los próximos cobros y su historial de renovaciones.

![Resumen de Subscription Tracker con gasto mensual y próximos cobros ficticios](assets/readme/resumen.png)

[Ver demostración de la aplicación (video, 37 s)](assets/readme/subscription-tracker-demo.webm)

> Las capturas utilizan servicios, importes y fechas ficticios. El proyecto incluye
> un laboratorio personal en AWS con acceso restringido; no hay una demo pública.

## Funcionalidades

- Crear, editar, activar, desactivar y eliminar suscripciones mensuales o anuales.
- Consultar el gasto mensual estimado y los cobros próximos o vencidos.
- Registrar renovaciones y consultar su historial desde el detalle de cada servicio.
- Crear una suscripción con un período ya pagado, guardándolo en el historial y avanzando el próximo cobro.
- Iniciar y cerrar sesión con Keycloak; la API protege sus rutas con tokens OIDC.
- Persistir datos en SQLite o PostgreSQL y administrar el esquema con Alembic.

<details>
<summary>Ver la lista de suscripciones</summary>

![Lista de tres suscripciones ficticias con precios y fechas de cobro](assets/readme/suscripciones.png)

</details>

## Tecnologías y arquitectura

| Área | Tecnologías |
| --- | --- |
| Interfaz | React, TypeScript, Vite |
| API | Python, FastAPI, SQLAlchemy |
| Datos | PostgreSQL, SQLite, Alembic |
| Identidad | Keycloak, OpenID Connect, Authorization Code con PKCE |
| Infraestructura | Docker Compose; laboratorio personal con AWS ECS/Fargate, RDS, ALB y ECR |
| Pruebas | pytest, Vitest, Playwright |

En local, Docker Compose inicia la aplicación, Keycloak y PostgreSQL. La aplicación
y Keycloak utilizan bases y usuarios separados. La API valida los tokens emitidos
por Keycloak y Alembic aplica las migraciones de la aplicación al arrancar.

```text
Navegador → React + TypeScript → FastAPI → PostgreSQL (aplicación)
                    │               ↑
                    └→ Keycloak ────┘
                           └──────────→ PostgreSQL (identidad)
```

El backend se construye con `app.bootstrap.create_app`, que permite inyectar un
Engine para pruebas y mantiene los servicios separados por aplicación. El comando
`app.main:app` sigue siendo el punto de entrada. La infraestructura de base de datos,
autenticación, servidor del frontend y utilidades neutrales se ubican en `app/shared`;
el código de negocio reside en los cuatro módulos, sin las capas globales anteriores.
Los cuatro módulos están organizados en `app/modules/{debts,subscriptions,utilities,expenses}`:
dominio y casos de uso sin dependencias de HTTP/ORM,
contratos de persistencia y adaptadores FastAPI/SQLAlchemy. Sus operaciones conservan
las transacciones, los bloqueos y el historial; Suscripciones mantiene el día ancla
y el calendario registrado para validar la reversión de cobros. Servicios conserva
el período mensual único y coordina cambios del catálogo y pagos bajo el mismo bloqueo.
Gastos conserva clasificación, anulación/restauración y reportes mensuales; sus cálculos
reciben una instantánea neutral obtenida mediante SQL y un reloj inyectable.

En el frontend, `src/app` compone el arranque, las rutas y el layout; `src/shared`
contiene transporte autenticado, autenticación, tema, UI y formatos comunes.
Los cuatro módulos (`src/features/subscriptions`, `utilities`, `debts` y `expenses`)
reúnen tipos, cliente API, hooks, páginas, formularios y resúmenes propios.
App y Dashboard los consumen mediante sus entradas públicas; Dashboard conserva
consultas independientes por módulo y separa estimaciones de pagos y gastos reales.
Gastos encapsula filtros de URL, categorías, movimientos paginados y análisis mensual.
Los comprobadores rechazan dependencias prohibidas y ciclos, incluidos imports de tipos,
sin excepciones. Las fachadas y los directorios globales anteriores fueron retirados.

`app.orm_registry.register_orm_models()` registra las nueve tablas de negocio sin crear
una aplicación ni conexiones; Alembic lo usa para obtener metadata completa. Las operaciones
SQLite de respaldo/restauración viven en infraestructura compartida y la importación
SQLite→PostgreSQL en `app/operations`; sus comandos de `scripts` se conservan.

El despliegue en AWS es un **entorno personal de aprendizaje**, con acceso
restringido por IP y autenticación. La configuración y herramientas específicas
de ese laboratorio están en esta rama; no se presentan como una demo pública.

## Inicio rápido

**Requisitos:** Docker y Docker Compose.

1. Crea el archivo de configuración y reemplaza las contraseñas de ejemplo:

   ```sh
   cp .env.example .env
   ```

2. Construye e inicia los servicios:

   ```sh
   docker compose up --build -d
   ```

3. Abre la consola de Keycloak en [127.0.0.1:8081](http://127.0.0.1:8081)
   con el administrador definido en `.env`. En el realm `subscriptions`, crea
   un usuario normal y asígnale una contraseña en **Credentials**.
4. Abre la aplicación en [127.0.0.1:8000](http://127.0.0.1:8000) e inicia
   sesión con ese usuario. La documentación de la API está en
   [127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

Usa `127.0.0.1` en lugar de `localhost`: el realm local permite las redirecciones
para ese origen. Para detener los servicios conservando los datos, ejecuta
`docker compose down`. Los detalles de configuración, pruebas y operación siguen
más abajo.

## Documentación del proyecto

Los planes, decisiones, tareas, contratos detallados y evidencias de verificación
se mantienen en el vault Obsidian **vault_control_budget**, junto a este repositorio
en el entorno local. No se duplican en el código fuente. El vault es personal y
no se incluye al clonar el repositorio; las instrucciones para ejecutar y probar
la aplicación están en este README y la API expone su contrato en `/docs`.

Notas principales en el vault:

- `Proyecto - Control Budget`: índice del proyecto.
- `Arquitectura modular - Plan y tareas`: tareas A0–A14 del refactor de backend
  y frontend en `feature/modular-architecture`.
- `Arquitectura modular - A12 Fronteras y guía`: dependencias permitidas, registro ORM
  y procedimiento para incorporar un módulo.
- `Servicios - Alcance y tareas`, `Deudas - Alcance y tareas` y
  `Gastos diarios - Alcance y tareas` e `Ingresos - Alcance y tareas`: alcance y seguimiento por módulo.
- `UI UX - Temas`: tema negro con acentos morados, modo claro y persistencia.

## Módulos disponibles

- **Suscripciones:** calendario mensual/anual, renovaciones, historial y registro
  de un período ya pagado al crear la suscripción.
- **Servicios:** aporte personal por mes, registros pendientes o históricos,
  corrección, confirmación y reversión de pagos, archivo y resumen mensual.
- **Deudas:** préstamos con cuotas mensuales, calendario, avance y saldo pendiente;
  confirmación, corrección y reversión de pagos completos.
- **Gastos diarios:** registro categorizado con cantidad e importe independientes,
  anulación/restauración, filtros y análisis mensual con gráficos y tablas.

La API de **Ingresos** está implementada en `/incomes`, `/income-categories` y
`/income-accounts`, con autenticación, categorías, cuentas Efectivo/BCP,
correcciones, anulación/restauración y análisis mensual de dinero recibido en
PEN. La interfaz en `/ingresos` permite registrar, editar, anular/restaurar y
filtrar movimientos, además de administrar categorías en `/ingresos/categorias`.
La vista Análisis muestra total mensual, distribución por categoría/cuenta,
evolución diaria/acumulada y comparación con el mes anterior, con tablas
accesibles. El Dashboard incluye su resumen independiente. No calcula saldos
ni incluye préstamos, transferencias o reembolsos como ingresos ganados.

El dashboard presenta sus resúmenes por separado. La app usa tema oscuro por
defecto; el botón de sol/luna permite cambiar a claro y recuerda la preferencia.

## Entorno local con Docker Compose

Docker Compose levanta la app web, PostgreSQL y Keycloak. PostgreSQL guarda la
app y Keycloak en bases y usuarios separados. El volumen `postgres-data`
conserva las bases entre reinicios; los puertos se enlazan solo a `127.0.0.1`.
Esta configuración es para aprendizaje local (`start-dev` de Keycloak), no para
producción.

Desde la raíz del proyecto, crea tu archivo local de configuración y cambia los
valores de ejemplo por contraseñas largas. Usa valores alfanuméricos para evitar
caracteres que deban escaparse dentro de la URL de conexión de la app:

```sh
cp .env.example .env
```

Construye e inicia los tres servicios:

```sh
docker compose up --build
```

La app aplica Alembic automáticamente al iniciar. Luego puedes abrir la app en
`http://127.0.0.1:8000`, OpenAPI en `http://127.0.0.1:8000/docs` y Keycloak en
`http://127.0.0.1:8081` (credenciales definidas en `.env`). Para detenerlos,
usa `Ctrl+C` y luego `docker compose down`; esto conserva los datos. Para borrar
también el volumen local de PostgreSQL y comenzar desde cero, ejecuta
`docker compose down -v`.

Puedes cambiar los puertos anfitrión en `.env` (`APP_HOST_PORT`,
`POSTGRES_HOST_PORT` y `KEYCLOAK_HOST_PORT`). El archivo `.env` y los datos de
la base no se guardan en Git.

Los scripts de inicialización de PostgreSQL se ejecutan únicamente al crear un
volumen vacío. Si cambias nombres/usuarios de las bases luego del primer inicio,
los valores de `.env` no recrearán ni modificarán las bases que ya existen.

### Realm y usuario de prueba de Keycloak

En el primer inicio, Compose importa el realm definido en
`keycloak/realms/subscriptions-realm.json`. Incluye el cliente público
`subscriptions-web`, Authorization Code con PKCE S256 y el audience mapper para
`subscriptions-api`. Las URLs permitidas corresponden a la app en el puerto
8000 y Vite en el 5173. Keycloak omite la importación si el realm ya existe;
reiniciar el contenedor no sobrescribe los cambios hechos en la consola.

En la consola de Keycloak crea un usuario normal dentro del realm `subscriptions`
y define una contraseña para probar. La app redirige al login al abrirla. Los
tokens viven solo en memoria del navegador; las llamadas a `/subscriptions`
envían un access token Bearer y FastAPI valida firma RS256, expiración, issuer y
audience con las claves públicas de Keycloak. Sin configuración OIDC la API falla
cerrada y responde que la autenticación no está configurada.

La configuración del navegador (`KEYCLOAK_PUBLIC_URL`, `KEYCLOAK_REALM` y
`KEYCLOAK_WEB_CLIENT_ID`) se sirve desde `/auth/config`. La API usa además
`KEYCLOAK_ISSUER_URL`, `KEYCLOAK_JWKS_URL` y `KEYCLOAK_API_AUDIENCE`. El issuer
debe coincidir exactamente con el claim `iss` del token; la URL JWKS debe ser
alcanzable desde el contenedor de la app. Para cambiar el realm o los IDs,
actualiza también el archivo JSON importado. El modo de prueba de la suite usa
una base temporal y desactiva autenticación explícitamente con
`SUBSCRIPTIONS_ENV=test`.

### Preparación de Keycloak para el laboratorio AWS

La imagen para el laboratorio tiene una configuración separada de Compose
local: usa arranque optimizado, PostgreSQL y health checks, e incluye un realm
cuyas URLs se obtienen de variables de entorno. La estimación de Fargate usa
`linux/amd64`; para construir la imagen para esa arquitectura desde la raíz del
proyecto:

```sh
docker build --platform linux/amd64 -f keycloak/aws/Dockerfile -t subscriptions-keycloak-aws:local .
```

En la definición de tarea de ECS deben configurarse al menos:

- `KC_DB_URL_HOST`, `KC_DB_URL_DATABASE`, `KC_DB_USERNAME` y `KC_DB_PASSWORD`:
  conexión a la base de Keycloak. La contraseña debe suministrarse como secreto.
- `KC_HOSTNAME`: URL HTTPS pública de Keycloak, por ejemplo `https://auth.example.com`.
- `KC_HTTP_ENABLED=true` y `KC_PROXY_HEADERS=xforwarded` para terminación TLS en
  el ALB. Permite conexiones a Keycloak solo desde el balanceador y configura
  las direcciones de proxy de confianza apropiadas para la red.
- `KC_BOOTSTRAP_ADMIN_USERNAME` y `KC_BOOTSTRAP_ADMIN_PASSWORD`: credenciales de
  administración inicial suministradas de forma segura.
- `KEYCLOAK_REALM`, `KEYCLOAK_WEB_CLIENT_ID`, `KEYCLOAK_API_AUDIENCE` y
  `KEYCLOAK_APP_ORIGIN`: valores del realm y origen HTTPS de la aplicación, por
  ejemplo `https://app.example.com`, sin barra final ni rutas.

El cliente acepta redirecciones dentro del origen configurado porque el frontend
conserva la URL actual al iniciar sesión; el retorno de logout usa ese origen.
El realm se importa únicamente si aún no existe: cambiar estas variables no
actualiza un realm ya importado. La API debe validar el issuer público exacto y
poder alcanzar el endpoint JWKS. El health check `/health/ready` escucha en el
puerto de gestión 9000; mantenlo accesible solo por la red necesaria para el
balanceador o la comprobación interna.

La imagen `linux/amd64` se desplegó en ECS y se verificaron HTTPS, conexión a
PostgreSQL, login y logout. El servicio es un laboratorio de uso personal;
siguen pendientes mejoras de operación y de verificación del certificado de RDS.

La aplicación también acepta `SUBSCRIPTIONS_DB_HOST`, `SUBSCRIPTIONS_DB_USER` y
`SUBSCRIPTIONS_DB_PASSWORD` para recibir credenciales separadas de Secrets Manager.
Usa PostgreSQL mediante TLS con `sslmode=require`: esta opción cifra la conexión,
pero no verifica la identidad del servidor. `SUBSCRIPTIONS_DATABASE_URL` tiene
prioridad sobre estas variables.

Para verificar una copia cifrada previamente descargada, usa un directorio con la
llave y certificado, y otro con `subscriptions.dump.p7m` y `keycloak.dump.p7m`:

```sh
bash scripts/verify-encrypted-backup.sh ../backups ../backups/2026-11-10
```

El comando pide la contraseña de la llave en la terminal y restaura las copias en
un contenedor PostgreSQL temporal sin red. Conserva la llave privada protegida y
su contraseña: ambas son necesarias para recuperar los datos.

## Instalación desde una copia limpia

Desde la raíz del proyecto, crea el entorno e instala las dependencias de la API:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Instala las dependencias de la interfaz una vez:

```sh
cd frontend
pnpm install
cd ..
```

## Base de datos local

El proyecto usa SQLite por defecto y Alembic. También admite PostgreSQL. Por
defecto, la base se guarda en `data/control_budget.db`, relativa a la raíz del
proyecto. El directorio se crea automáticamente. Los archivos SQLite están
excluidos de Git.

Para elegir otra ubicación, configura `SUBSCRIPTIONS_DATABASE_URL` con una URL
de SQLAlchemy. Por ejemplo:

```sh
export SUBSCRIPTIONS_DATABASE_URL="sqlite:////ruta/absoluta/subscriptions.db"
```

Para PostgreSQL utiliza el driver Psycopg 3 incluido en las dependencias:

```sh
export SUBSCRIPTIONS_DATABASE_URL="postgresql+psycopg://usuario:clave@localhost:5432/subscriptions"
```

La misma migración de Alembic crea el esquema en ambos motores. Las operaciones
de confirmar y deshacer renovaciones conservan la serialización: SQLite toma un
bloqueo de escritura antes de leer; PostgreSQL bloquea la fila de la suscripción
dentro de la transacción.

## Migrar los datos locales a PostgreSQL

Detén la aplicación y crea primero una copia verificada de SQLite con el comando
de respaldo de abajo. Configura `SUBSCRIPTIONS_DATABASE_URL` para apuntar a una
base PostgreSQL vacía. Aplica el esquema y ejecuta primero la prevalidación:

```sh
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m scripts.migrate_sqlite_to_postgres --source /ruta/subscriptions-backup.db --dry-run
```

Si los conteos son correctos, repite el comando sin `--dry-run` para importar.
La herramienta exige un destino vacío y actualizado, conserva IDs, importes,
fechas e historial, y sincroniza la secuencia de renovaciones. Si la importación
falla, revierte todos los cambios del destino; el archivo SQLite queda intacto.
Después puedes iniciar la app usando la URL de PostgreSQL.

Desde la raíz del proyecto, crea o actualiza el esquema con:

```sh
.venv/bin/python -m alembic upgrade head
```

Para revisar el estado aplicado:

```sh
.venv/bin/python -m alembic current
```

La migración crea `subscriptions` y `renewals`. Los importes persistidos se
guardan en centavos enteros; las renovaciones conservan la fecha programada,
fecha e importe pagados y una copia del calendario resultante para permitir
validar una futura reversión. Ambos motores aplican claves foráneas, incluida
la eliminación en cascada del historial al borrar una suscripción.

## Respaldo y restauración

Detén la API antes de restaurar. Los comandos siguientes se ejecutan desde la
raíz del proyecto y usan la base definida por `SUBSCRIPTIONS_DATABASE_URL` o,
si no está configurada, `data/control_budget.db`.

Crea un respaldo nuevo. El comando verifica la integridad y el esquema SQLite y
no sobrescribe un archivo existente:

```sh
.venv/bin/python -m scripts.backup_db --output "$HOME/Documents/control-budget-backups/subscriptions-$(date +%Y%m%d-%H%M%S).db"
```

Copia los respaldos a otro medio o ubicación para conservarlos si falla el
equipo. Para restaurar, pasa el archivo y confirma explícitamente el reemplazo:

```sh
.venv/bin/python -m scripts.restore_db --input "$HOME/Documents/control-budget-backups/subscriptions-20261010-120000.db" --confirm
.venv/bin/python -m alembic upgrade head
```

Antes de reemplazar una base existente, el comando guarda automáticamente una
copia `*.pre-restore-*.db` junto a la base activa. Si la restauración falla
antes del reemplazo, conserva la base activa. Tras actualizar las migraciones,
puedes iniciar la aplicación normalmente.

## Desarrollo de la aplicación web

En una terminal, desde la raíz del proyecto, inicia la API:

```sh
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

En una segunda terminal, inicia Vite:

```sh
cd frontend
pnpm dev
```

Abre `http://127.0.0.1:5173`. Vite reenvía `/auth` y las rutas API de los módulos a la API local, incluidas
`/incomes`, `/income-categories` y `/income-accounts`.

## Pruebas del frontend

Desde `frontend/`, ejecuta las pruebas unitarias y el chequeo de tipos:

```sh
pnpm test
pnpm typecheck
```

`pnpm test` ejecuta también las pruebas del comprobador de arquitectura.
`pnpm build` comprueba las fronteras antes de verificar tipos y compilar.
Para ejecutar solo la comprobación:

```sh
pnpm check:architecture
```

El código compartido no depende de funcionalidades. Composición y otras funcionalidades
acceden a cada módulo por su entrada pública; los imports internos quedan dentro del módulo.
El control abarca todo `src`, incluido el arranque y las pruebas, y detecta ciclos de
imports normales, de tipos, reexportaciones y cargas dinámicas literales.

Para el recorrido de navegador, instala Chromium una vez y ejecuta:

```sh
pnpm exec playwright install chromium
pnpm test:e2e
```

El runner compila la web, inicia FastAPI con una base SQLite temporal en el puerto `8010` y elimina esa base al terminar.

## Servir la aplicación compilada

Desde `frontend/`, compila la web y luego inicia FastAPI desde la raíz:

```sh
pnpm build
cd ..
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

FastAPI sirve la web en `http://127.0.0.1:8000` y la documentación de la API en `/docs`.
El directorio `frontend/dist` se genera con el build y no se versiona.

## Iniciar solo la API

```sh
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

La API usa el repositorio SQLite configurado. Ejecuta primero la migración para
que existan las tablas antes de iniciar FastAPI.

## Pruebas

```sh
.venv/bin/python -m pytest -q
```

La suite comprueba las fronteras y ciclos de imports de todo el backend, y rechaza
rutas retiradas en pruebas, scripts y migraciones. Para ejecutar el control por separado:

```sh
.venv/bin/python -m scripts.check_architecture
```

El núcleo modular permite biblioteca estándar y Pydantic, sin FastAPI ni SQLAlchemy.
Los módulos backend no se importan entre sí ni dependen de composición o herramientas.
Los controles analizan código sin ejecutarlo y rechazan cargas dinámicas no verificables
en la aplicación. La guía detallada para añadir módulos está en el vault.

Las referencias automatizadas anteriores al refactor están en
`tests/contracts/fixtures/`: OpenAPI y esquema de SQLite/PostgreSQL. La suite
compara los contratos actuales con estas referencias y verifica autenticación
en cada operación de negocio. El inventario y los resultados de A1 están en
la nota `Arquitectura modular - A1 Contratos y línea base` del vault.

Solo ante un cambio de contrato aprobado, regenera explícitamente las referencias
y revisa el diff antes de aceptarlo; no las actualices para ocultar una regresión:

```sh
.venv/bin/python -m scripts.capture_contract_baseline --write
```

La integración con PostgreSQL es optativa. Usa una base dedicada para pruebas;
cada test crea y elimina un esquema temporal dentro de ella:

```sh
SUBSCRIPTIONS_TEST_POSTGRES_URL="postgresql+psycopg://usuario:clave@localhost:5432/subscriptions_test" \
  .venv/bin/python -m pytest tests/integration -q
```

Para ejecutar la suite completa sin configurar una base ni usar tus credenciales,
con Docker activo:

```sh
.venv/bin/python -m scripts.run_postgres_tests
```

Este comando inicia PostgreSQL 18 temporal con un puerto aleatorio en `127.0.0.1` y
almacenamiento en RAM, ejecuta la suite y elimina el contenedor al terminar. No monta
volúmenes de la app ni lee `.env`. Puedes pasar argumentos de pytest, por ejemplo:

```sh
.venv/bin/python -m scripts.run_postgres_tests tests/integration -q
```
