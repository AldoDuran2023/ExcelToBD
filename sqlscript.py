"""Análisis, división y traducción de scripts SQL multi-motor."""
import re
import sqlglot

# nombre SQLAlchemy / alias común -> dialecto de sqlglot
SQLGLOT = {
    'postgresql': 'postgres', 'postgres': 'postgres',
    'mysql': 'mysql', 'mariadb': 'mysql',
    'sqlite': 'sqlite',
    'mssql': 'tsql', 'tsql': 'tsql',
    'oracle': 'oracle',
}


def norm_dialect(name):
    return SQLGLOT.get((name or '').strip().lower())


_DELIM_RE = re.compile(r'[ \t]*DELIMITER[ \t]+(\S+)[ \t]*(?:\r?\n|$)', re.I)
_GO_RE = re.compile(r'[ \t]*GO[ \t]*(?:\r?\n|$)', re.I)
_DOLLAR_RE = re.compile(r'\$[A-Za-z_]*\$')
_COMMENTS_RE = re.compile(r'--[^\n]*|/\*.*?\*/', re.S)


def _has_code(text, dialect):
    t = _COMMENTS_RE.sub('', text)
    if dialect == 'mysql':
        t = re.sub(r'#[^\n]*', '', t)
    return bool(t.strip())


def split_statements(script, dialect=None):
    """Divide un script en sentencias respetando comillas, comentarios,
    $$ de PostgreSQL, DELIMITER de MySQL y GO de SQL Server."""
    out, buf = [], []
    i, n, delim = 0, len(script), ';'

    def flush():
        text = ''.join(buf).strip()
        buf.clear()
        if text and _has_code(text, dialect):
            out.append(text)

    while i < n:
        at_line_start = i == 0 or script[i - 1] == '\n'
        if at_line_start:
            m = _DELIM_RE.match(script, i)
            if m:
                flush(); delim = m.group(1); i = m.end(); continue
            if dialect == 'tsql':
                m = _GO_RE.match(script, i)
                if m:
                    flush(); i = m.end(); continue

        ch = script[i]
        two = script[i:i + 2]

        if two == '--' or (ch == '#' and dialect == 'mysql'):
            j = script.find('\n', i); j = n if j == -1 else j
            buf.append(script[i:j]); i = j; continue
        if two == '/*':
            j = script.find('*/', i + 2); j = n if j == -1 else j + 2
            buf.append(script[i:j]); i = j; continue
        if ch in ('\'', '"', '`'):
            j = i + 1
            while j < n:
                if script[j] == '\\' and dialect == 'mysql' and ch != '`':
                    j += 2; continue
                if script[j] == ch:
                    if j + 1 < n and script[j + 1] == ch:  # comilla duplicada
                        j += 2; continue
                    break
                j += 1
            buf.append(script[i:j + 1]); i = j + 1; continue
        if ch == '$' and dialect in (None, 'postgres'):
            m = _DOLLAR_RE.match(script, i)
            if m and (i == 0 or not (script[i - 1].isalnum() or script[i - 1] == '_')):
                tag = m.group(0)
                j = script.find(tag, m.end()); j = n if j == -1 else j + len(tag)
                buf.append(script[i:j]); i = j; continue
        if script.startswith(delim, i):
            flush(); i += len(delim); continue
        buf.append(ch); i += 1

    flush()
    return out


def statement_type(stmt):
    t = _COMMENTS_RE.sub('', stmt).strip()
    m = re.match(r'[A-Za-z]+', t)
    return m.group(0).upper() if m else '?'


def is_destructive(stmt, stype):
    if stype in ('DROP', 'TRUNCATE'):
        return True
    if stype in ('DELETE', 'UPDATE') and not re.search(r'\bWHERE\b', stmt, re.I):
        return True
    if stype == 'ALTER' and re.search(r'\bDROP\b', stmt, re.I):
        return True
    return False


_MYSQL_TABLE_OPTS = re.compile(
    r'\s+(?:ENGINE|AUTO_INCREMENT|DEFAULT\s+CHARSET|CHARSET|COLLATE|ROW_FORMAT|COMMENT)\s*=\s*(?:\'[^\']*\'|\w+)', re.I)


def translate(stmt, src, tgt):
    """Traduce una sentencia de src a tgt. Devuelve None si no hay cambios."""
    if not src or not tgt or src == tgt:
        return None
    out = sqlglot.transpile(stmt, read=src, write=tgt)[0]
    if src == 'mysql' and tgt != 'mysql':
        out = _MYSQL_TABLE_OPTS.sub('', out)
    return out if out != stmt else None


def prepare(script, source=None, target_engine=None):
    """Devuelve la lista de sentencias a ejecutar, con su traducción si aplica."""
    src = norm_dialect(source)
    tgt = norm_dialect(target_engine)
    lex = src or tgt
    items = []
    for idx, stmt in enumerate(split_statements(script, lex), 1):
        stype = statement_type(stmt)
        item = {'index': idx, 'type': stype, 'original': stmt, 'sql': stmt,
                'translated': False, 'warn': None, 'destructive': is_destructive(stmt, stype)}
        try:
            new = translate(stmt, src, tgt)
            if new:
                item['sql'] = new; item['translated'] = True
        except Exception as e:
            item['warn'] = 'No se pudo traducir; se ejecutará tal cual. ' + str(e).splitlines()[0][:160]
        items.append(item)
    return items
