import math
import time
from flask import Blueprint, render_template, request, jsonify
from sqlalchemy.exc import SQLAlchemyError
from db import build_engine, friendly_error, ConnectionConfigError
from sqlscript import prepare

sql_bp = Blueprint('sql', __name__)
MAX_ROWS = 200


def _cell(v):
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else str(v)
    if isinstance(v, (bytes, bytearray, memoryview)):
        return f'<{len(bytes(v))} bytes>'
    return str(v)


@sql_bp.route('/sql')
def sql_page():
    return render_template('sql.html')


@sql_bp.route('/sql/parse', methods=['POST'])
def sql_parse():
    """Divide el script y (si aplica) lo traduce al motor destino. No ejecuta nada."""
    d = request.json or {}
    script = d.get('script') or ''
    if len(script) > 2_000_000:
        return jsonify({'error': 'El script supera 2 MB'}), 413
    items = prepare(script, d.get('source'), d.get('target'))
    return jsonify({'success': True, 'statements': items})


@sql_bp.route('/sql/run', methods=['POST'])
def sql_run():
    d = request.json or {}
    script = d.get('script') or ''
    mode = d.get('mode', 'transaction')   # 'transaction' | 'continue'
    if not script.strip():
        return jsonify({'error': 'El script está vacío'}), 400
    if len(script) > 2_000_000:
        return jsonify({'error': 'El script supera 2 MB'}), 413

    engine = None
    raw = None
    try:
        engine = build_engine(d.get('connection'))
        statements = prepare(script, d.get('source'), engine.dialect.name)
        if not statements:
            return jsonify({'error': 'No se encontraron sentencias ejecutables'}), 400

        raw = engine.raw_connection()          # DBAPI directo: sin interpretar % ni :param
        results, failed, t_all = [], False, time.perf_counter()

        for st in statements:
            res = {'index': st['index'], 'type': st['type'], 'sql': st['sql'],
                   'translated': st['translated'], 'status': 'ok'}
            if failed and mode == 'transaction':
                res['status'] = 'skipped'; results.append(res); continue
            cur = raw.cursor()
            t0 = time.perf_counter()
            try:
                cur.execute(st['sql'])
                if cur.description:
                    cols = [c[0] for c in cur.description]
                    rows = cur.fetchmany(MAX_ROWS + 1)
                    res.update(columns=cols, rows=[[_cell(v) for v in r] for r in rows[:MAX_ROWS]],
                               truncated=len(rows) > MAX_ROWS)
                else:
                    res['rowcount'] = cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else None
                if mode == 'continue':
                    raw.commit()
            except Exception as e:
                failed = True
                res['status'] = 'error'
                res['error'] = friendly_error(e) if 'denied' in str(e).lower() else str(getattr(e, 'orig', e)).strip()[:600]
                try:
                    raw.rollback()
                except Exception:
                    pass
            finally:
                res['ms'] = round((time.perf_counter() - t0) * 1000, 1)
                try:
                    cur.close()
                except Exception:
                    pass
            results.append(res)

        if mode == 'transaction':
            if failed:
                raw.rollback(); committed = False
            else:
                raw.commit(); committed = True
        else:
            committed = any(r['status'] == 'ok' for r in results)

        ok = sum(r['status'] == 'ok' for r in results)
        err = sum(r['status'] == 'error' for r in results)
        return jsonify({
            'success': True, 'dialect': engine.dialect.name, 'mode': mode, 'committed': committed,
            'summary': {'total': len(results), 'ok': ok, 'errors': err,
                        'skipped': len(results) - ok - err,
                        'ms': round((time.perf_counter() - t_all) * 1000, 1)},
            'results': results,
        })
    except ConnectionConfigError as e:
        return jsonify({'error': str(e)}), 400
    except (SQLAlchemyError, Exception) as e:
        return jsonify({'error': 'No se pudo conectar: ' + friendly_error(e)}), 503
    finally:
        if raw is not None:
            try: raw.close()
            except Exception: pass
        if engine is not None:
            engine.dispose()
