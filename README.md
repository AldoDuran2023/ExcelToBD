# Excel Studio

Aplicación web local para **llevar datos de Excel a bases de datos**, **ejecutar scripts SQL entre distintos motores** y **cruzar listados por nombre** para recuperar correos. Hecha con Flask, pandas y SQLAlchemy.

## Qué puedes hacer

### 1. Migrar Excel a base de datos (`/`)
- Sube un `.xlsx` / `.xls`, elige las columnas y revisa la vista previa.
- Inserta en **PostgreSQL, MySQL/MariaDB o SQLite**, local o en la nube (con SSL).
- La tabla se crea automáticamente, con tipos inferidos, y la inserción es transaccional.
- Muestra el SQL parametrizado y las tuplas generadas.

### 2. Ejecutar scripts SQL (`/sql`)
- Pega o arrastra un archivo `.sql` completo.
- Divide el script en sentencias respetando comillas, comentarios, `$$` (PostgreSQL), `DELIMITER` (MySQL) y `GO` (SQL Server).
- **Traduce la sintaxis entre motores** (MySQL, PostgreSQL, SQLite, SQL Server, Oracle) con [sqlglot](https://github.com/tobymao/sqlglot), mostrando el original y lo que se ejecutará.
- Dos modos: **todo o nada** (transacción con rollback) o **sentencia a sentencia**.
- Detecta operaciones destructivas (`DROP`, `TRUNCATE`, `DELETE`/`UPDATE` sin `WHERE`) y pide confirmación.
- Resultados por sentencia: estado, tiempo, filas afectadas o tabla del `SELECT`.

### 3. Cruzar archivos (`/compare`)
- Compara los nombres de dos Excel con coincidencia difusa y umbral ajustable.
- Obtiene el correo de cada persona, exporta los resultados y genera una copia del archivo con la columna `Correo` completada.

## Inicio rápido

```bash
# 1. Entorno
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Configuración (valores por defecto para el Docker local)
cp .env.example .env

# 3. Base de datos local de ejemplo
docker compose up -d

# 4. Ejecutar
python app.py                      # http://localhost:5000
```

### Datos de la BD local (Docker)
| Campo | Valor |
|---|---|
| Host / Puerto | `localhost` / `5432` |
| Base de datos | `excel_db` |
| Usuario / Contraseña | `excel_user` / `excel_pass` |

En la interfaz, **Local (.env)** usa esta base sin configurar nada. **Personalizada** permite indicar cualquier servidor o pegar una URL SQLAlchemy, por ejemplo `postgresql://user:pass@host:5432/db`.

## Estructura

```
app.py                 # Punto de entrada Flask
db.py                  # Conexiones dinámicas (SQLAlchemy) y errores legibles
sqlscript.py           # División y traducción de scripts SQL
routes/
  excel_routes.py      # Migración Excel → BD
  sql_routes.py        # Análisis y ejecución de scripts
  compare.py           # Cruce de archivos por nombre
templates/             # base, migrar, SQL, comparar y componente de conexión
static/                # app.css / app.js (sistema de diseño propio)
docker-compose.yml     # PostgreSQL 16 local
```

## Motores soportados

| Motor | Driver incluido |
|---|---|
| PostgreSQL | `psycopg2` |
| MySQL / MariaDB | `PyMySQL` |
| SQLite | integrado |
| SQL Server, Oracle | vía URL; requieren instalar su driver |

## Seguridad
- Está pensada para **uso local**. Ejecuta el SQL con las credenciales que se ingresen, por lo que **no debe exponerse a internet sin autenticación**.
- Las credenciales no se guardan en el servidor; el navegador las recuerda solo durante la pestaña.
- Los nombres de tabla se validan y las inserciones usan parámetros.
- `.env` y `uploads/` están excluidos del repositorio.

## Stack
Flask · pandas · openpyxl · SQLAlchemy · psycopg2 · PyMySQL · sqlglot · HTML/CSS/JS sin frameworks.
