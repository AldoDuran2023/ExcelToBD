import os
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url

# motor -> (driver SQLAlchemy, puerto por defecto)
ENGINES = {
    'postgresql': ('postgresql+psycopg2', 5432),
    'mysql': ('mysql+pymysql', 3306),
    'sqlite': ('sqlite', None),
}


class ConnectionConfigError(ValueError):
    """Datos de conexión incompletos o inválidos (error del usuario)."""


def friendly_error(exc):
    """Traduce errores de los drivers a mensajes claros con la causa probable."""
    raw = str(getattr(exc, 'orig', exc))
    low = raw.lower()
    if 'password authentication failed' in low or 'access denied' in low:
        return 'Usuario o contraseña incorrectos.'
    if 'does not exist' in low and 'database' in low or 'unknown database' in low:
        return 'La base de datos indicada no existe en ese servidor. Revisa el nombre.'
    if 'does not support ssl' in low:
        return 'El servidor no admite SSL. Desmarca «Usar SSL» (normal en Docker local).'
    if 'no encryption' in low or 'ssl required' in low or 'ssl connection is required' in low or 'require_secure_transport' in low:
        return 'El servidor exige SSL. Marca «Usar SSL».'
    if 'could not translate host name' in low or 'name or service not known' in low or 'getaddrinfo' in low or 'temporary failure in name resolution' in low:
        return 'No se encontró el host. Revisa que esté bien escrito.'
    if 'connection refused' in low or "can't connect" in low:
        return 'Conexión rechazada: no hay un servidor escuchando en ese host y puerto. ¿Está encendido (docker compose up -d)?'
    if 'timeout' in low or 'timed out' in low:
        return 'Tiempo de espera agotado. En la nube, revisa que tu IP esté autorizada en el firewall.'
    if 'pg_hba.conf' in low:
        return 'El servidor rechazó la conexión desde esta IP (pg_hba.conf). Autoriza tu IP en el servidor.'
    if 'no such file' in low or 'unable to open database' in low:
        return 'No se pudo abrir el archivo SQLite. Revisa la ruta.'
    if 'could not parse' in low or 'invalid url' in low:
        return 'La URL no es válida. Formato: postgresql://usuario:clave@host:5432/basedatos'
    if "can't load plugin" in low or 'no module named' in low:
        return 'Motor no soportado: falta el driver para esa URL.'
    return raw.strip().splitlines()[0][:300]


def build_engine(conn=None):
    """Crea un engine desde:
      - {'url': 'postgresql://user:pass@host:5432/db'}  (cualquier URL SQLAlchemy)
      - {'engine','host','port','database','user','password','ssl'}
      - nada: usa las variables DB_* del .env (BD local de Docker)
    """
    conn = conn or {}
    connect_args = {}

    if 'url' in conn and not (conn.get('url') or '').strip():
        raise ConnectionConfigError('Escribe la URL de conexión.')

    if conn.get('url'):
        url = make_url(conn['url'].strip())
        if url.drivername == 'postgres':
            url = url.set(drivername='postgresql+psycopg2')
        elif url.drivername == 'postgresql':
            url = url.set(drivername='postgresql+psycopg2')
        elif url.drivername == 'mysql':
            url = url.set(drivername='mysql+pymysql')
    else:
        engine_name = conn.get('engine') or 'postgresql'
        if engine_name not in ENGINES:
            raise ValueError(f'Motor no soportado: {engine_name}')
        driver, default_port = ENGINES[engine_name]

        if engine_name == 'sqlite':
            if not (conn.get('database') or '').strip():
                raise ConnectionConfigError('Indica la ruta del archivo SQLite.')
            url = URL.create(driver, database=conn['database'].strip())
        elif not conn:
            # Sin datos: usar la BD local definida en .env
            url = URL.create(
                driver,
                host=os.getenv('DB_HOST', 'localhost'),
                port=int(os.getenv('DB_PORT', default_port)),
                database=os.getenv('DB_NAME', 'excel_db'),
                username=os.getenv('DB_USER', 'excel_user'),
                password=os.getenv('DB_PASSWORD', 'excel_pass'),
            )
        else:
            missing = [label for key, label in
                       (('host', 'Host'), ('database', 'Base de datos'), ('user', 'Usuario'))
                       if not (conn.get(key) or '').strip()]
            if missing:
                raise ConnectionConfigError('Falta completar: ' + ', '.join(missing) + '.')
            port = (str(conn.get('port') or '')).strip() or str(default_port)
            if not port.isdigit():
                raise ConnectionConfigError('El puerto debe ser un número (por ejemplo 5432).')
            url = URL.create(
                driver,
                host=conn['host'].strip(),
                port=int(port),
                database=conn['database'].strip(),
                username=conn['user'].strip(),
                password=conn.get('password') or None,
            )

    # SSL para BDs en la nube (RDS, Supabase, Neon, Azure, etc.)
    if conn.get('ssl'):
        if url.drivername.startswith('postgresql'):
            connect_args['sslmode'] = 'require'
        elif url.drivername.startswith('mysql'):
            connect_args['ssl'] = {'check_hostname': False}

    if url.drivername.startswith('postgresql'):
        connect_args.setdefault('connect_timeout', 8)
    elif url.drivername.startswith('mysql'):
        connect_args.setdefault('connect_timeout', 8)

    return create_engine(url, connect_args=connect_args, pool_pre_ping=True)


def test_connection(conn=None):
    engine = build_engine(conn)
    try:
        with engine.connect() as c:
            version = None
            try:
                version = c.execute(text('SELECT version()')).scalar()
            except Exception:
                c.rollback()
                version = engine.dialect.name
        return {'dialect': engine.dialect.name, 'version': str(version)[:120]}
    finally:
        engine.dispose()


def insert_dataframe(df, table_name, conn=None):
    """Inserta el DataFrame; crea la tabla si no existe (tipos inferidos por pandas)."""
    engine = build_engine(conn)
    try:
        with engine.begin() as c:  # una transacción: todo o nada
            df.to_sql(table_name, c, if_exists='append', index=False, chunksize=1000)
        return len(df)
    finally:
        engine.dispose()
