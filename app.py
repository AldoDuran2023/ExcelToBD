from flask import Flask, render_template, request, jsonify
from routes.excel_routes import excel_bp
import os
from dotenv import load_dotenv
load_dotenv()
import pandas as pd
from werkzeug.utils import secure_filename
from routes.compare import compare_bp
from routes.sql_routes import sql_bp

app = Flask(__name__)

# Configuración
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB
app.config['ALLOWED_EXTENSIONS'] = {'xlsx', 'xls'}

# Crear carpeta uploads si no existe
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Registrar blueprint
app.register_blueprint(excel_bp)
app.register_blueprint(compare_bp)
app.register_blueprint(sql_bp)

if __name__ == '__main__':
    app.run(debug=True)
