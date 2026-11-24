from flask import Blueprint, render_template, request, jsonify, current_app
from werkzeug.utils import secure_filename
import pandas as pd
import numpy as np
import os
import re
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from werkzeug.utils import secure_filename
from db import insert_dataframe, test_connection, friendly_error, ConnectionConfigError

excel_bp = Blueprint('excel', __name__)

def allowed_file(filename):
    """Verifica que el archivo tenga una extensión permitida"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in current_app.config['ALLOWED_EXTENSIONS']

@excel_bp.route('/')
def index():
    return render_template('index.html')


@excel_bp.route('/upload', methods=['POST'])
def upload_file():
    """Sube el archivo Excel y obtiene las columnas disponibles"""
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No se envió ningún archivo'}), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No se seleccionó ningún archivo'}), 400

        if not allowed_file(file.filename):
            return jsonify({'error': 'Solo se permiten archivos .xlsx y .xls'}), 400

        filename = secure_filename(file.filename)
        filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)

        df = pd.read_excel(filepath, nrows=5)
        df = df.replace({pd.NA: None, np.nan: None})
        columns = df.columns.tolist()
        preview_data = df.to_dict('records')

        df_full = pd.read_excel(filepath)
        df_full = df_full.replace({pd.NA: None, np.nan: None})
        total_rows = len(df_full)

        return jsonify({
            'success': True,
            'filename': filename,
            'columns': columns,
            'preview': preview_data,
            'total_rows': total_rows
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@excel_bp.route('/process', methods=['POST'])
def process_data():
    """Procesa el archivo Excel y devuelve tuplas para inserción"""
    try:
        data = request.json
        filename = data.get('filename')
        selected_columns = data.get('columns', [])

        if not filename or not selected_columns:
            return jsonify({'error': 'Faltan parámetros'}), 400

        filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
        if not os.path.exists(filepath):
            return jsonify({'error': 'Archivo no encontrado'}), 404

        df = pd.read_excel(filepath, usecols=selected_columns)
        df = df.replace({pd.NA: None, np.nan: None})

        if len(selected_columns) == 1:
            tuplas = [(row[0],) for row in df.values]
        else:
            tuplas = [tuple(row) for row in df.values]

        return jsonify({
            'success': True,
            'columns': selected_columns,
            'total_rows': len(tuplas),
            'tuplas': tuplas[:1000],
            'sample_tuple': tuplas[0] if tuplas else None
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@excel_bp.route('/insert-db', methods=['POST'])
def insert_to_database():
    """Inserta los datos del Excel en PostgreSQL"""
    try:
        data = request.json
        filename = data.get('filename')
        selected_columns = data.get('columns', [])
        table_name = (data.get('table_name') or '').strip()

        if not filename or not selected_columns or not table_name:
            return jsonify({'error': 'Faltan parámetros'}), 400
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,62}', table_name):
            return jsonify({'error': 'Nombre de tabla inválido (use letras, números y _)'}), 400

        filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], secure_filename(filename))
        if not os.path.exists(filepath):
            return jsonify({'error': 'Archivo no encontrado'}), 404

        df = pd.read_excel(filepath, usecols=selected_columns)
        inserted = insert_dataframe(df, table_name, data.get('connection'))

        return jsonify({
            'success': True,
            'message': f'Se insertaron {inserted} registros en la tabla "{table_name}"',
            'records_processed': inserted
        })

    except ConnectionConfigError as e:
        return jsonify({'error': str(e)}), 400
    except OperationalError as e:
        return jsonify({'error': friendly_error(e)}), 503
    except SQLAlchemyError as e:
        return jsonify({'error': 'Error de base de datos: ' + friendly_error(e)}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@excel_bp.route('/db/test', methods=['POST'])
def db_test():
    """Prueba una conexión sin insertar nada"""
    try:
        info = test_connection((request.json or {}).get('connection'))
        return jsonify({'success': True, **info})
    except ConnectionConfigError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': friendly_error(e)}), 503
