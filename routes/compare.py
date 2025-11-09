from flask import Blueprint, render_template, request, jsonify
import pandas as pd
import numpy as np
import os
from werkzeug.utils import secure_filename
from difflib import SequenceMatcher

compare_bp = Blueprint('compare', __name__)

UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'xlsx', 'xls'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def normalize_name(name):
    """Normaliza nombres para comparación"""
    if pd.isna(name) or name is None:
        return ""
    return str(name).strip().lower()

def names_match(name1, name2, threshold=0.85):
    """Compara dos nombres con un umbral de similitud"""
    norm1 = normalize_name(name1)
    norm2 = normalize_name(name2)
    
    if not norm1 or not norm2:
        return False
    
    # Comparación exacta
    if norm1 == norm2:
        return True
    
    # Comparación por similitud
    similarity = SequenceMatcher(None, norm1, norm2).ratio()
    return similarity >= threshold

@compare_bp.route('/compare')
def compare_page():
    return render_template('compare.html')

@compare_bp.route('/compare/upload-files', methods=['POST'])
def upload_files():
    """Sube dos archivos Excel para comparación"""
    try:
        if 'file1' not in request.files or 'file2' not in request.files:
            return jsonify({'error': 'Se requieren dos archivos'}), 400
        
        file1 = request.files['file1']
        file2 = request.files['file2']
        
        if file1.filename == '' or file2.filename == '':
            return jsonify({'error': 'Ambos archivos son requeridos'}), 400
        
        if not allowed_file(file1.filename) or not allowed_file(file2.filename):
            return jsonify({'error': 'Solo se permiten archivos .xlsx y .xls'}), 400
        
        # Guardar archivos
        filename1 = 'file1_' + secure_filename(file1.filename)
        filename2 = 'file2_' + secure_filename(file2.filename)
        
        filepath1 = os.path.join(UPLOAD_FOLDER, filename1)
        filepath2 = os.path.join(UPLOAD_FOLDER, filename2)
        
        file1.save(filepath1)
        file2.save(filepath2)
        
        # Leer columnas de ambos archivos
        df1 = pd.read_excel(filepath1, nrows=5)
        df2 = pd.read_excel(filepath2, nrows=5)
        
        df1 = df1.replace({np.nan: None})
        df2 = df2.replace({np.nan: None})
        
        # Obtener información de ambos archivos
        df1_full = pd.read_excel(filepath1)
        df2_full = pd.read_excel(filepath2)
        
        return jsonify({
            'success': True,
            'file1': {
                'filename': filename1,
                'columns': df1.columns.tolist(),
                'preview': df1.to_dict('records'),
                'total_rows': len(df1_full)
            },
            'file2': {
                'filename': filename2,
                'columns': df2.columns.tolist(),
                'preview': df2.to_dict('records'),
                'total_rows': len(df2_full)
            }
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@compare_bp.route('/compare/process', methods=['POST'])
def process_comparison():
    """Compara los nombres de dos archivos y genera tuplas"""
    try:
        data = request.json
        filename1 = data.get('filename1')
        filename2 = data.get('filename2')
        name_column1 = data.get('name_column1')
        name_column2 = data.get('name_column2')
        email_column = data.get('email_column')
        email_source = data.get('email_source')  # 'file1' o 'file2'
        threshold = float(data.get('threshold', 0.85))
        
        if not all([filename1, filename2, name_column1, name_column2, email_column, email_source]):
            return jsonify({'error': 'Faltan parámetros requeridos'}), 400
        
        filepath1 = os.path.join(UPLOAD_FOLDER, filename1)
        filepath2 = os.path.join(UPLOAD_FOLDER, filename2)
        
        # Leer archivos
        df1 = pd.read_excel(filepath1)
        df2 = pd.read_excel(filepath2)
        
        # Determinar qué archivo tiene los correos
        df_eventos = df1 if email_source == 'file1' else df2
        df_correos = df2 if email_source == 'file2' else df1
        name_col_eventos = name_column1 if email_source == 'file1' else name_column2
        name_col_correos = name_column2 if email_source == 'file2' else name_column1
        
        # Resultados
        matches = []
        no_matches = []
        
        # Comparar cada nombre del archivo de eventos con el archivo de correos
        for idx1, row1 in df_eventos.iterrows():
            name1 = row1[name_col_eventos]
            email = row1.get(email_column, None)
            
            if pd.isna(name1):
                continue
            
            found = False
            for idx2, row2 in df_correos.iterrows():
                name2 = row2[name_col_correos]
                
                if names_match(name1, name2, threshold):
                    # Si el correo viene del archivo de correos, tómalo de ahí
                    if email_source != 'file1' or pd.isna(email):
                        email = row2.get(email_column, None)
                    
                    matches.append({
                        'nombre': str(name1),
                        'correo': str(email) if not pd.isna(email) else None,
                        'matched_with': str(name2),
                        'similarity': round(SequenceMatcher(None, 
                                          normalize_name(name1), 
                                          normalize_name(name2)).ratio(), 3)
                    })
                    found = True
                    break
            
            if not found:
                no_matches.append({
                    'nombre': str(name1),
                    'correo': None  # Siempre None para no coincidencias
                })
        
        # Generar tuplas (nombre, correo)
        tuplas = [(match['nombre'], match['correo']) for match in matches]
        
        return jsonify({
            'success': True,
            'matches': matches,
            'no_matches': no_matches,
            'tuplas': tuplas,
            'statistics': {
                'total_file1': len(df1),
                'total_file2': len(df2),
                'matches_found': len(matches),
                'no_matches': len(no_matches),
                'match_percentage': round((len(matches) / len(df_eventos) * 100), 2) if len(df_eventos) > 0 else 0
            }
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@compare_bp.route('/compare/export', methods=['POST'])
def export_results():
    """Exporta los resultados a un archivo Excel"""
    try:
        data = request.json
        matches = data.get('matches', [])
        no_matches = data.get('no_matches', [])
        
        # Crear DataFrames
        df_matches = pd.DataFrame(matches)
        df_no_matches = pd.DataFrame(no_matches)
        
        # Guardar en Excel con múltiples hojas
        output_file = os.path.join(UPLOAD_FOLDER, 'resultados_comparacion.xlsx')
        with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
            df_matches.to_excel(writer, sheet_name='Coincidencias', index=False)
            df_no_matches.to_excel(writer, sheet_name='Sin Coincidencias', index=False)
        
        return jsonify({
            'success': True,
            'message': 'Resultados exportados exitosamente',
            'filename': 'resultados_comparacion.xlsx'
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@compare_bp.route('/compare/complete-emails', methods=['POST'])
def complete_emails():
    """Completa los correos en el archivo que no los tiene"""
    try:
        data = request.json
        filename1 = data.get('filename1')
        filename2 = data.get('filename2')
        name_column1 = data.get('name_column1')
        name_column2 = data.get('name_column2')
        email_column = data.get('email_column')
        email_source = data.get('email_source')
        matches = data.get('matches', [])
        threshold = float(data.get('threshold', 0.85))
        
        filepath1 = os.path.join(UPLOAD_FOLDER, filename1)
        filepath2 = os.path.join(UPLOAD_FOLDER, filename2)
        
        # Determinar qué archivo necesita los correos
        if email_source == 'file1':
            # Los correos están en archivo 1, completar archivo 2
            df_to_complete = pd.read_excel(filepath2)
            name_col = name_column2
            target_filename = 'file2_con_correos.xlsx'
        else:
            # Los correos están en archivo 2, completar archivo 1
            df_to_complete = pd.read_excel(filepath1)
            name_col = name_column1
            target_filename = 'file1_con_correos.xlsx'
        
        # Crear diccionario de coincidencias: nombre -> correo
        email_dict = {}
        for match in matches:
            # Normalizar el nombre original del archivo a completar
            original_name = match.get('nombre') if email_source == 'file1' else match.get('matched_with')
            if email_source == 'file2':
                original_name = match.get('nombre') if match.get('matched_with') else None
            
            # Buscar cuál es el nombre del archivo a completar
            for idx, row in df_to_complete.iterrows():
                name_in_file = row[name_col]
                if names_match(name_in_file, match['nombre'], threshold) or \
                   names_match(name_in_file, match.get('matched_with', ''), threshold):
                    email_dict[idx] = match['correo']
                    break
        
        # Agregar columna de correo si no existe
        if 'Correo' not in df_to_complete.columns:
            df_to_complete['Correo'] = None
        
        # Completar los correos
        for idx, email in email_dict.items():
            df_to_complete.at[idx, 'Correo'] = email
        
        # Guardar archivo completado
        output_path = os.path.join(UPLOAD_FOLDER, target_filename)
        df_to_complete.to_excel(output_path, index=False)
        
        # Estadísticas
        total_rows = len(df_to_complete)
        completed_rows = len([v for v in df_to_complete['Correo'] if v is not None and str(v) != 'None'])
        
        return jsonify({
            'success': True,
            'message': f'Archivo completado exitosamente',
            'filename': target_filename,
            'statistics': {
                'total_rows': total_rows,
                'completed_emails': completed_rows,
                'completion_percentage': round((completed_rows / total_rows * 100), 2) if total_rows > 0 else 0
            }
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500