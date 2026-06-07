import io
import os
import secrets
import smtplib
import time
from email.message import EmailMessage
from functools import wraps

from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
import mysql.connector
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from gemini_detector import analizar_comida, preguntar_ia


app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "nutryzone-dev-secret")


@app.after_request
def add_no_cache_headers(response):
    if response.content_type and "text/html" in response.content_type:
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, private"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


def load_local_env():
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    if not os.path.exists(env_path):
        return

    with open(env_path, "r", encoding="utf-8") as env_file:
        for raw_line in env_file:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_local_env()

DB_NAME = os.environ.get("MYSQL_DATABASE", "flask_db")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "zonenutry@gmail.com")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")
MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "zonenutry@gmail.com")
MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
MAIL_HOST = os.environ.get("MAIL_HOST", "smtp.gmail.com")
MAIL_PORT = int(os.environ.get("MAIL_PORT", "587"))
TWO_FACTOR_TTL_SECONDS = 10 * 60
db_config = {
    "host": os.environ.get("MYSQL_HOST", "localhost"),
    "user": os.environ.get("MYSQL_USER", "root"),
    "password": os.environ.get("MYSQL_PASSWORD", ""),
    "database": DB_NAME,
}

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024


def init_database():
    """Create the database/table if MySQL is available."""
    server_config = db_config.copy()
    server_config.pop("database", None)

    with mysql.connector.connect(**server_config) as conexion:
        cursor = conexion.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}`")
        cursor.execute(f"USE `{DB_NAME}`")
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS usuarios (
                id INT AUTO_INCREMENT PRIMARY KEY,
                nombre VARCHAR(50) NOT NULL,
                apellido VARCHAR(50) NOT NULL,
                celular VARCHAR(20) NOT NULL,
                edad INT NOT NULL,
                sexo VARCHAR(20) NOT NULL,
                peso DECIMAL(5, 2) NOT NULL,
                altura DECIMAL(3, 2) NOT NULL,
                objetivo VARCHAR(30) NOT NULL,
                correo VARCHAR(120) NULL,
                clave_hash VARCHAR(255) NULL,
                recovery_token VARCHAR(120) NULL,
                rol ENUM('usuario', 'administrador') NOT NULL DEFAULT 'usuario',
                creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS administradores (
                id INT AUTO_INCREMENT PRIMARY KEY,
                nombre VARCHAR(50) NOT NULL,
                apellido VARCHAR(50) NOT NULL,
                correo VARCHAR(120) NOT NULL UNIQUE,
                clave_hash VARCHAR(255) NOT NULL,
                recovery_token VARCHAR(120) NULL,
                creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        ensure_column(cursor, "usuarios", "correo", "VARCHAR(120) NULL")
        ensure_column(cursor, "usuarios", "clave_hash", "VARCHAR(255) NULL")
        ensure_column(cursor, "usuarios", "recovery_token", "VARCHAR(120) NULL")
        ensure_column(cursor, "administradores", "recovery_token", "VARCHAR(120) NULL")
        ensure_column(
            cursor,
            "usuarios",
            "rol",
            "ENUM('usuario', 'administrador') NOT NULL DEFAULT 'usuario'",
        )
        ensure_column(
            cursor,
            "usuarios",
            "creado_en",
            "TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS registros_comida (
                id INT AUTO_INCREMENT PRIMARY KEY,
                usuario_id INT NOT NULL,
                creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                total_calorias DECIMAL(8,1) NOT NULL DEFAULT 0,
                altura_estimada_cm DECIMAL(5,2) DEFAULT NULL,
                alimentos JSON NOT NULL,
                FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS auditoria_logs (
                id INT AUTO_INCREMENT PRIMARY KEY,
                usuario_id INT NULL,
                usuario_nombre VARCHAR(100) NULL,
                usuario_rol VARCHAR(20) NULL,
                accion VARCHAR(80) NOT NULL,
                detalle TEXT NULL,
                ip_address VARCHAR(45) NULL,
                creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_auditoria_creado (creado_en),
                INDEX idx_auditoria_accion (accion),
                INDEX idx_auditoria_usuario (usuario_id)
            )
            """
        )
        ensure_unique_index(cursor, "usuarios", "correo", "idx_usuarios_correo")
        ensure_default_admin(cursor)
        conexion.commit()
        cursor.close()


def ensure_column(cursor, table_name, column_name, definition):
    cursor.execute(
        """
        SELECT COUNT(*)
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND COLUMN_NAME = %s
        """,
        (DB_NAME, table_name, column_name),
    )
    if cursor.fetchone()[0] == 0:
        cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")


def ensure_unique_index(cursor, table_name, column_name, index_name):
    cursor.execute(
        """
        SELECT COUNT(*)
        FROM INFORMATION_SCHEMA.STATISTICS
        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND INDEX_NAME = %s
        """,
        (DB_NAME, table_name, index_name),
    )
    if cursor.fetchone()[0] == 0:
        cursor.execute(
            f"""
            UPDATE {table_name}
            SET {column_name} = CONCAT('usuario', id, '@nutryzone.local')
            WHERE {column_name} IS NULL OR {column_name} = ''
            """
        )
        cursor.execute(f"ALTER TABLE {table_name} ADD UNIQUE INDEX {index_name} ({column_name})")


def ensure_default_admin(cursor):
    cursor.execute(
        """
        SELECT id
        FROM administradores
        WHERE correo = 'admin@nutryzone.com'
        LIMIT 1
        """
    )
    old_admin = cursor.fetchone()
    if old_admin:
        cursor.execute("SELECT id FROM administradores WHERE correo = %s LIMIT 1", (ADMIN_EMAIL,))
        if not cursor.fetchone():
            cursor.execute(
                "UPDATE administradores SET correo = %s WHERE id = %s",
                (ADMIN_EMAIL, old_admin[0]),
            )

    cursor.execute("SELECT id FROM administradores WHERE correo = %s LIMIT 1", (ADMIN_EMAIL,))
    if cursor.fetchone():
        return

    cursor.execute(
        """
        SELECT nombre, apellido, correo, clave_hash
        FROM usuarios
        WHERE rol = 'administrador' AND correo = %s
        LIMIT 1
        """,
        (ADMIN_EMAIL,),
    )
    admin_actual = cursor.fetchone()

    if admin_actual:
        cursor.execute(
            """
            INSERT INTO administradores (nombre, apellido, correo, clave_hash, recovery_token)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (*admin_actual, secrets.token_urlsafe(32)),
        )
    else:
        cursor.execute(
            """
            INSERT INTO administradores (nombre, apellido, correo, clave_hash, recovery_token)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                "Administrador",
                "Nutryzone",
                ADMIN_EMAIL,
                generate_password_hash(ADMIN_PASSWORD),
                secrets.token_urlsafe(32),
            ),
        )

    cursor.execute("DELETE FROM usuarios WHERE rol = 'administrador' AND correo = %s", (ADMIN_EMAIL,))


def get_form_data():
    required_fields = (
        "nombre",
        "apellido",
        "correo",
        "clave",
        "celular",
        "edad",
        "sexo",
        "peso",
        "altura",
        "objetivo",
    )
    data = {field: request.form.get(field, "").strip() for field in required_fields}

    if any(not value for value in data.values()):
        raise ValueError("Todos los campos del perfil son obligatorios.")

    if "@" not in data["correo"]:
        raise ValueError("Ingresa un correo valido.")
    if len(data["clave"]) < 6:
        raise ValueError("La clave debe tener al menos 6 caracteres.")

    try:
        data["edad"] = int(data["edad"])
        data["peso"] = float(data["peso"])
        data["altura"] = float(data["altura"])
    except ValueError as exc:
        raise ValueError("Edad, peso y altura deben ser valores numericos.") from exc

    if not 10 <= data["edad"] <= 99:
        raise ValueError("La edad debe estar entre 10 y 99.")
    if not 30 <= data["peso"] <= 300:
        raise ValueError("El peso debe estar entre 30 y 300 kg.")
    if not 1 <= data["altura"] <= 2.5:
        raise ValueError("La altura debe estar entre 1.00 y 2.50 m.")

    return data


def get_account_form_data(require_password=False):
    rol = request.form.get("rol", "usuario").strip()
    if rol not in ("usuario", "administrador"):
        raise ValueError("Selecciona un rol valido.")

    required_fields = ("nombre", "apellido", "correo")
    data = {field: request.form.get(field, "").strip() for field in required_fields}
    data["rol"] = rol
    data["clave"] = request.form.get("clave", "").strip()

    if any(not data[field] for field in required_fields):
        raise ValueError("Nombre, apellido y correo son obligatorios.")
    if "@" not in data["correo"]:
        raise ValueError("Ingresa un correo valido.")
    if require_password and len(data["clave"]) < 6:
        raise ValueError("La clave debe tener al menos 6 caracteres.")
    if data["clave"] and len(data["clave"]) < 6:
        raise ValueError("La clave debe tener al menos 6 caracteres.")

    if rol == "usuario":
        user_fields = ("celular", "edad", "sexo", "peso", "altura", "objetivo")
        data.update({field: request.form.get(field, "").strip() for field in user_fields})
        if any(not data[field] for field in user_fields):
            raise ValueError("Todos los campos nutricionales del usuario son obligatorios.")

        try:
            data["edad"] = int(data["edad"])
            data["peso"] = float(data["peso"])
            data["altura"] = float(data["altura"])
        except ValueError as exc:
            raise ValueError("Edad, peso y altura deben ser valores numericos.") from exc

        if not 10 <= data["edad"] <= 99:
            raise ValueError("La edad debe estar entre 10 y 99.")
        if not 30 <= data["peso"] <= 300:
            raise ValueError("El peso debe estar entre 30 y 300 kg.")
        if not 1 <= data["altura"] <= 2.5:
            raise ValueError("La altura debe estar entre 1.00 y 2.50 m.")
    else:
        data.update(
            {
                "celular": "",
                "edad": "",
                "sexo": "",
                "peso": "",
                "altura": "",
                "objetivo": "",
            }
        )

    return data


def build_recovery_file(correo, rol, token):
    content = (
        "NUTRYZONE_RECUPERACION\n"
        f"correo={correo}\n"
        f"rol={rol}\n"
        f"token={token}\n"
    )
    filename = f"recuperacion_nutryzone_{correo.replace('@', '_at_')}.txt"
    return content, filename


def parse_recovery_file(file_storage):
    if not file_storage or not file_storage.filename:
        raise ValueError("Sube tu archivo de recuperacion.")
    if not file_storage.filename.lower().endswith(".txt"):
        raise ValueError("El archivo de recuperacion debe ser .txt.")

    text = file_storage.read().decode("utf-8", errors="ignore")
    data = {}
    for line in text.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            data[key.strip().lower()] = value.strip()

    if not data.get("token"):
        raise ValueError("El archivo de recuperacion no es valido.")

    return data


def account_table(rol):
    if rol == "administrador":
        return "administradores"
    if rol == "usuario":
        return "usuarios"
    raise ValueError("Rol invalido.")


def find_account_by_recovery(correo, token):
    init_database()

    with mysql.connector.connect(**db_config) as conexion:
        cursor = conexion.cursor(dictionary=True)
        for rol, table in (("administrador", "administradores"), ("usuario", "usuarios")):
            cursor.execute(
                f"""
                SELECT id, nombre, apellido, correo, recovery_token, %s AS rol
                FROM {table}
                WHERE correo = %s AND recovery_token = %s
                LIMIT 1
                """,
                (rol, correo, token),
            )
            account = cursor.fetchone()
            if account:
                cursor.close()
                return account
        cursor.close()
        return None


def generate_new_recovery_file(rol, account_id):
    init_database()

    table = account_table(rol)
    token = secrets.token_urlsafe(32)

    with mysql.connector.connect(**db_config) as conexion:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute(f"SELECT correo FROM {table} WHERE id = %s LIMIT 1", (account_id,))
        account = cursor.fetchone()
        if not account:
            cursor.close()
            raise ValueError("La cuenta no existe.")

        cursor.execute(f"UPDATE {table} SET recovery_token = %s WHERE id = %s", (token, account_id))
        conexion.commit()
        cursor.close()

    return build_recovery_file(account["correo"], rol, token)


def send_recovery_txt(content, filename):
    return send_file(
        io.BytesIO(content.encode("utf-8")),
        mimetype="text/plain",
        as_attachment=True,
        download_name=filename,
    )


def send_two_factor_code(correo, nombre, codigo):
    if not MAIL_PASSWORD:
        raise RuntimeError(
            "Falta configurar MAIL_PASSWORD con la contrasena de aplicacion de Gmail."
        )

    logo_path = os.path.join(os.path.dirname(__file__), "static", "logo.png")
    with open(logo_path, "rb") as f:
        logo_data = f.read()

    html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="margin:0;padding:0;background:#f4f7f0;font-family:'Segoe UI',system-ui,sans-serif;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f7f0;padding:40px 20px;">
    <tr>
      <td align="center">
        <table role="presentation" width="520" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:20px;overflow:hidden;box-shadow:0 4px 24px rgba(40,80,10,.10);">
          <tr>
            <td style="background:#4a8c1c;padding:30px 40px;text-align:center;">
              <img src="cid:logo@nutryzone" alt="Nutryzone" width="56" height="56" style="border-radius:14px;background:#fff;padding:6px;display:inline-block;">
              <h1 style="color:#fff;font-size:1.4rem;margin:10px 0 0;font-weight:700;">Nutryzone</h1>
            </td>
          </tr>
          <tr>
            <td style="padding:36px 40px;">
              <h2 style="font-size:1.1rem;color:#1a2410;margin:0 0 6px;">Hola {nombre},</h2>
              <p style="color:#4a5e38;font-size:.92rem;line-height:1.6;margin:0 0 20px;">Ingresa el siguiente codigo para verificar tu inicio de sesion:</p>
              <div style="background:#f4f7f0;border-radius:14px;padding:20px;text-align:center;margin-bottom:20px;">
                <span style="font-size:2rem;font-weight:800;letter-spacing:8px;color:#4a8c1c;font-family:monospace;">{codigo}</span>
              </div>
              <p style="color:#7a9060;font-size:.8rem;margin:0 0 4px;">
                <strong style="color:#c97320;">Importante:</strong> Este codigo vence en <strong>10 minutos</strong>.
              </p>
              <p style="color:#7a9060;font-size:.8rem;margin:0;">
                Si no intentaste iniciar sesion, ignora este mensaje.
              </p>
            </td>
          </tr>
          <tr>
            <td style="background:#eaefe3;padding:16px 40px;text-align:center;">
              <p style="color:#7a9060;font-size:.75rem;margin:0;">&copy; 2026 Nutryzone &mdash; Hecho para comer mejor</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    message = EmailMessage()
    message["Subject"] = "Codigo de verificacion Nutryzone"
    message["From"] = MAIL_USERNAME
    message["To"] = correo
    message.set_content(
        f"Hola {nombre},\n\n"
        f"Tu codigo de verificacion Nutryzone es: {codigo}\n\n"
        "Este codigo vence en 10 minutos.\n"
        "Si no intentaste iniciar sesion, ignora este mensaje.\n"
    )
    message.add_alternative(html, subtype="html")

    html_part = message.get_payload()[1]
    html_part.make_related()
    html_part.add_related(
        logo_data,
        "image",
        "png",
        cid="<logo@nutryzone>",
        disposition="inline",
        filename="logo.png",
    )

    with smtplib.SMTP(MAIL_HOST, MAIL_PORT, timeout=20) as smtp:
        smtp.starttls()
        smtp.login(MAIL_USERNAME, MAIL_PASSWORD)
        smtp.send_message(message)


def start_two_factor_login(usuario):
    codigo = f"{secrets.randbelow(1000000):06d}"
    session.clear()
    session["pending_2fa"] = {
        "usuario_id": usuario["id"],
        "nombre": usuario["nombre"],
        "correo": usuario["correo"],
        "rol": usuario["rol"],
        "codigo_hash": generate_password_hash(codigo),
        "expires_at": int(time.time()) + TWO_FACTOR_TTL_SECONDS,
    }
    send_two_factor_code(usuario["correo"], usuario["nombre"], codigo)


def finish_login_from_pending():
    pending = session.pop("pending_2fa", None)
    session["usuario_id"] = pending["usuario_id"]
    session["nombre"] = pending["nombre"]
    session["rol"] = pending["rol"]

    if pending["rol"] == "administrador":
        return redirect(url_for("admin"))
    return redirect(url_for("perfil"))


def save_user_profile(perfil):
    init_database()

    with mysql.connector.connect(**db_config) as conexion:
        cursor = conexion.cursor()
        recovery_token = secrets.token_urlsafe(32)
        cursor.execute(
            """
            INSERT INTO usuarios
                (nombre, apellido, celular, edad, sexo, peso, altura, objetivo, correo, clave_hash, recovery_token, rol)
            VALUES
                (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'usuario')
            """,
            (
                perfil["nombre"],
                perfil["apellido"],
                perfil["celular"],
                perfil["edad"],
                perfil["sexo"],
                perfil["peso"],
                perfil["altura"],
                perfil["objetivo"],
                perfil["correo"],
                generate_password_hash(perfil["clave"]),
                recovery_token,
            ),
        )
        conexion.commit()
        cursor.close()
        return recovery_token


def email_exists(cursor, correo, current_role=None, current_id=None):
    cursor.execute("SELECT id FROM usuarios WHERE correo = %s LIMIT 1", (correo,))
    usuario = cursor.fetchone()
    if usuario and not (current_role == "usuario" and usuario[0] == current_id):
        return True

    cursor.execute("SELECT id FROM administradores WHERE correo = %s LIMIT 1", (correo,))
    admin = cursor.fetchone()
    if admin and not (current_role == "administrador" and admin[0] == current_id):
        return True

    return False


def create_account(data):
    init_database()

    with mysql.connector.connect(**db_config) as conexion:
        cursor = conexion.cursor()
        if email_exists(cursor, data["correo"]):
            raise ValueError("Ya existe una cuenta con ese correo.")

        if data["rol"] == "administrador":
            recovery_token = secrets.token_urlsafe(32)
            cursor.execute(
                """
                INSERT INTO administradores (nombre, apellido, correo, clave_hash, recovery_token)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    data["nombre"],
                    data["apellido"],
                    data["correo"],
                    generate_password_hash(data["clave"]),
                    recovery_token,
                ),
            )
        else:
            recovery_token = secrets.token_urlsafe(32)
            cursor.execute(
                """
                INSERT INTO usuarios
                    (nombre, apellido, celular, edad, sexo, peso, altura, objetivo, correo, clave_hash, recovery_token, rol)
                VALUES
                    (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'usuario')
                """,
                (
                    data["nombre"],
                    data["apellido"],
                    data["celular"],
                    data["edad"],
                    data["sexo"],
                    data["peso"],
                    data["altura"],
                    data["objetivo"],
                    data["correo"],
                    generate_password_hash(data["clave"]),
                    recovery_token,
                ),
            )
        conexion.commit()
        cursor.close()


def find_user_by_login(correo):
    init_database()

    with mysql.connector.connect(**db_config) as conexion:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, nombre, apellido, correo, clave_hash, 'administrador' AS rol
            FROM administradores
            WHERE correo = %s
            LIMIT 1
            """,
            (correo,),
        )
        usuario = cursor.fetchone()
        if usuario:
            cursor.close()
            return usuario

        cursor.execute(
            """
            SELECT id, nombre, apellido, correo, clave_hash, 'usuario' AS rol
            FROM usuarios
            WHERE correo = %s
            LIMIT 1
            """,
            (correo,),
        )
        usuario = cursor.fetchone()
        cursor.close()
        return usuario


def list_accounts():
    init_database()

    with mysql.connector.connect(**db_config) as conexion:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, nombre, apellido, correo, celular, edad, sexo, peso, altura, objetivo, 'usuario' AS rol
            FROM usuarios
            WHERE rol = 'usuario'
            ORDER BY id DESC
            """
        )
        usuarios = cursor.fetchall()
        cursor.execute(
            """
            SELECT
                id,
                nombre,
                apellido,
                correo,
                '' AS celular,
                '' AS edad,
                '' AS sexo,
                '' AS peso,
                '' AS altura,
                '' AS objetivo,
                'administrador' AS rol
            FROM administradores
            ORDER BY id DESC
            """
        )
        administradores = cursor.fetchall()
        cursor.close()
        return administradores + usuarios


def get_account(rol, account_id):
    init_database()

    with mysql.connector.connect(**db_config) as conexion:
        cursor = conexion.cursor(dictionary=True)
        if rol == "administrador":
            cursor.execute(
                """
                SELECT
                    id,
                    nombre,
                    apellido,
                    correo,
                    '' AS celular,
                    '' AS edad,
                    '' AS sexo,
                    '' AS peso,
                    '' AS altura,
                    '' AS objetivo,
                    'administrador' AS rol
                FROM administradores
                WHERE id = %s
                LIMIT 1
                """,
                (account_id,),
            )
        else:
            cursor.execute(
                """
                SELECT id, nombre, apellido, correo, celular, edad, sexo, peso, altura, objetivo, 'usuario' AS rol
                FROM usuarios
                WHERE id = %s
                LIMIT 1
                """,
                (account_id,),
            )
        account = cursor.fetchone()
        cursor.close()
        return account


def update_account(current_role, account_id, data):
    init_database()

    with mysql.connector.connect(**db_config) as conexion:
        cursor = conexion.cursor()
        if email_exists(cursor, data["correo"], current_role, account_id):
            raise ValueError("Ya existe una cuenta con ese correo.")

        password_sql = ""
        password_params = ()
        if data["clave"]:
            password_sql = ", clave_hash = %s"
            password_params = (generate_password_hash(data["clave"]),)

        if current_role == data["rol"] == "administrador":
            cursor.execute(
                f"""
                UPDATE administradores
                SET nombre = %s, apellido = %s, correo = %s {password_sql}
                WHERE id = %s
                """,
                (
                    data["nombre"],
                    data["apellido"],
                    data["correo"],
                    *password_params,
                    account_id,
                ),
            )
        elif current_role == data["rol"] == "usuario":
            cursor.execute(
                f"""
                UPDATE usuarios
                SET
                    nombre = %s,
                    apellido = %s,
                    celular = %s,
                    edad = %s,
                    sexo = %s,
                    peso = %s,
                    altura = %s,
                    objetivo = %s,
                    correo = %s
                    {password_sql}
                WHERE id = %s
                """,
                (
                    data["nombre"],
                    data["apellido"],
                    data["celular"],
                    data["edad"],
                    data["sexo"],
                    data["peso"],
                    data["altura"],
                    data["objetivo"],
                    data["correo"],
                    *password_params,
                    account_id,
                ),
            )
        else:
            old_account = get_account(current_role, account_id)
            if not old_account:
                raise ValueError("La cuenta que intentas editar no existe.")
            if not data["clave"]:
                cursor.execute(
                    f"SELECT clave_hash, recovery_token FROM {'administradores' if current_role == 'administrador' else 'usuarios'} WHERE id = %s",
                    (account_id,),
                )
                old_auth = cursor.fetchone()
                clave_hash = old_auth[0]
                recovery_token = old_auth[1] or secrets.token_urlsafe(32)
            else:
                clave_hash = generate_password_hash(data["clave"])
                cursor.execute(
                    f"SELECT recovery_token FROM {'administradores' if current_role == 'administrador' else 'usuarios'} WHERE id = %s",
                    (account_id,),
                )
                recovery_token = (cursor.fetchone() or [None])[0] or secrets.token_urlsafe(32)

            if data["rol"] == "administrador":
                cursor.execute(
                    """
                    INSERT INTO administradores (nombre, apellido, correo, clave_hash, recovery_token)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (data["nombre"], data["apellido"], data["correo"], clave_hash, recovery_token),
                )
                cursor.execute("DELETE FROM usuarios WHERE id = %s", (account_id,))
            else:
                cursor.execute(
                    """
                    INSERT INTO usuarios
                        (nombre, apellido, celular, edad, sexo, peso, altura, objetivo, correo, clave_hash, recovery_token, rol)
                    VALUES
                        (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'usuario')
                    """,
                    (
                        data["nombre"],
                        data["apellido"],
                        data["celular"],
                        data["edad"],
                        data["sexo"],
                        data["peso"],
                        data["altura"],
                        data["objetivo"],
                        data["correo"],
                        clave_hash,
                        recovery_token,
                    ),
                )
                cursor.execute("DELETE FROM administradores WHERE id = %s", (account_id,))

        conexion.commit()
        cursor.close()


def delete_account(rol, account_id):
    init_database()

    if rol == "administrador" and session.get("rol") == "administrador" and session.get("usuario_id") == account_id:
        raise ValueError("No puedes eliminar tu propia cuenta de administrador.")

    with mysql.connector.connect(**db_config) as conexion:
        cursor = conexion.cursor()
        if rol == "administrador":
            cursor.execute("DELETE FROM administradores WHERE id = %s", (account_id,))
        else:
            cursor.execute("DELETE FROM usuarios WHERE id = %s", (account_id,))
        conexion.commit()
        cursor.close()



def log_audit(accion, detalle=None):
    try:
        init_database()
        with mysql.connector.connect(**db_config) as conexion:
            cursor = conexion.cursor()
            cursor.execute(
                """INSERT INTO auditoria_logs
                   (usuario_id, usuario_nombre, usuario_rol, accion, detalle, ip_address)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (
                    session.get("usuario_id"),
                    session.get("nombre"),
                    session.get("rol"),
                    accion,
                    detalle,
                    request.remote_addr,
                ),
            )
            conexion.commit()
    except Exception:
        pass


def login_required(role=None):
    def decorator(view):
        @wraps(view)
        def wrapped_view(*args, **kwargs):
            if "usuario_id" not in session:
                return redirect(url_for("login"))
            if role and session.get("rol") != role:
                return redirect(url_for("perfil"))
            return view(*args, **kwargs)

        return wrapped_view

    return decorator


@app.route("/", methods=["GET"])
def index():
    log_audit("navegacion", "Vio pagina: Inicio")
    return render_template("index.html")


@app.route("/terminos", methods=["GET"])
def terminos():
    log_audit("navegacion", "Vio pagina: Terminos y condiciones")
    return render_template("terminos.html")


@app.route("/registro", methods=["GET", "POST"])
def registro():
    if request.method == "GET":
        log_audit("navegacion", "Vio pagina: Registro")
    if request.method == "POST":
        if not request.form.get("acepto_terminos"):
            return render_template("registro.html", error="Debes aceptar los Terminos y Condiciones para registrarte."), 400
        try:
            perfil = get_form_data()
            save_user_profile(perfil)
            log_audit("registro", f"Usuario registrado: {perfil['correo']}")
            return render_template("registro.html", mensaje="Usuario registrado correctamente")
        except ValueError as err:
            return render_template("registro.html", error=str(err)), 400
        except mysql.connector.Error as err:
            return render_template(
                "registro.html",
                error=(
                    "No fue posible guardar el usuario en MySQL. "
                    "Verifica que el servidor este encendido y que usuario/password sean correctos. "
                    f"Detalle: {err}"
                ),
            ), 500

    return render_template("registro.html")


@app.route("/login", methods=["GET"])
@app.route("/login", methods=["POST"])
def login():
    if request.method == "GET":
        log_audit("navegacion", "Vio pagina: Login")
    if request.method == "POST":
        correo = request.form.get("correo", "").strip().lower()
        clave = request.form.get("clave", "")

        try:
            usuario = find_user_by_login(correo)
        except mysql.connector.Error as err:
            return render_template(
                "login.html",
                error=f"No fue posible conectar con MySQL. Detalle: {err}",
            ), 500

        if not usuario or not usuario["clave_hash"]:
            return render_template(
                "login.html",
                error="Correo o clave incorrectos.",
            ), 401

        if not check_password_hash(usuario["clave_hash"], clave):
            return render_template(
                "login.html",
                error="Correo o clave incorrectos.",
            ), 401

        try:
            start_two_factor_login(usuario)
        except Exception as err:
            return render_template(
                "login.html",
                error=f"No fue posible enviar el codigo de verificacion. Detalle: {err}",
            ), 500

        return redirect(url_for("verificar_codigo"))

    return render_template("login.html")


@app.route("/verificar-codigo", methods=["GET", "POST"])
def verificar_codigo():
    pending = session.get("pending_2fa")
    if not pending:
        return redirect(url_for("login"))

    if request.method == "GET":
        log_audit("navegacion", "Vio pagina: Verificar codigo 2FA")
    if request.method == "POST":
        codigo = request.form.get("codigo", "").strip()

        if int(time.time()) > pending.get("expires_at", 0):
            session.pop("pending_2fa", None)
            return render_template(
                "verificar_codigo.html",
                error="El codigo vencio. Inicia sesion de nuevo.",
                correo=pending.get("correo"),
            ), 400

        if not check_password_hash(pending["codigo_hash"], codigo):
            return render_template(
                "verificar_codigo.html",
                error="Codigo incorrecto.",
                correo=pending.get("correo"),
            ), 401

        log_audit("login", f"Inicio de sesion: {pending.get('correo')} ({pending.get('rol')})")
        return finish_login_from_pending()

    return render_template("verificar_codigo.html", correo=pending.get("correo"))


@app.route("/reenviar-codigo", methods=["POST"])
def reenviar_codigo():
    pending = session.get("pending_2fa")
    if not pending:
        return redirect(url_for("login"))

    codigo = f"{secrets.randbelow(1000000):06d}"
    pending["codigo_hash"] = generate_password_hash(codigo)
    pending["expires_at"] = int(time.time()) + TWO_FACTOR_TTL_SECONDS
    session["pending_2fa"] = pending

    try:
        send_two_factor_code(pending["correo"], pending["nombre"], codigo)
    except Exception as err:
        return render_template(
            "verificar_codigo.html",
            error=f"No fue posible reenviar el codigo. Detalle: {err}",
            correo=pending.get("correo"),
        ), 500

    return render_template(
        "verificar_codigo.html",
        mensaje="Codigo reenviado.",
        correo=pending.get("correo"),
    )


@app.route("/recuperar", methods=["GET"])
def recuperar():
    log_audit("navegacion", "Vio pagina: Recuperar cuenta")
    return render_template("recuperar.html")


@app.route("/recuperar-cuenta", methods=["POST"])
def recuperar_cuenta():
    correo = request.form.get("correo", "").strip().lower()

    try:
        file_data = parse_recovery_file(request.files.get("archivo_recuperacion"))
        correo_archivo = file_data.get("correo", "").strip().lower()
        correo_busqueda = correo or correo_archivo
        if correo and correo_archivo and correo != correo_archivo:
            raise ValueError("El correo no coincide con el archivo de recuperacion.")

        usuario = find_account_by_recovery(correo_busqueda, file_data["token"])
    except (ValueError, mysql.connector.Error) as err:
        return render_template("recuperar.html", recovery_error=str(err)), 400

    if not usuario:
        return render_template(
            "recuperar.html",
            recovery_error="No fue posible recuperar la cuenta con ese archivo.",
        ), 401

    log_audit("recuperacion_cuenta", f"Cuenta recuperada: {usuario['correo']} ({usuario['rol']})")

    session["usuario_id"] = usuario["id"]
    session["nombre"] = usuario["nombre"]
    session["rol"] = usuario["rol"]

    if usuario["rol"] == "administrador":
        return redirect(url_for("admin"))
    return redirect(url_for("perfil"))


@app.route("/mi-archivo-recuperacion", methods=["GET"])
@login_required()
def my_recovery_file():
    log_audit("navegacion", "Descargo: Archivo de recuperacion")
    content, filename = generate_new_recovery_file(session["rol"], session["usuario_id"])
    return send_recovery_txt(content, filename)


@app.route("/perfil", methods=["GET"])
@login_required("usuario")
def perfil():
    log_audit("navegacion", "Vio pagina: Perfil")
    return render_template("perfil.html", nombre=session.get("nombre"))


@app.route("/admin", methods=["GET"])
@login_required("administrador")
def admin():
    log_audit("navegacion", "Vio pagina: Panel admin")
    try:
        usuarios = list_accounts()
    except mysql.connector.Error as err:
        return render_template("admin.html", usuarios=[], error=str(err)), 500

    return render_template("admin.html", usuarios=usuarios)


@app.route("/admin/cuentas/nueva", methods=["GET", "POST"])
@login_required("administrador")
def admin_create_account():
    if request.method == "GET":
        log_audit("navegacion", "Vio pagina: Admin - Crear cuenta")
    if request.method == "POST":
        try:
            data = get_account_form_data(require_password=True)
            create_account(data)
            log_audit("admin_crear_cuenta", f"Admin creo cuenta: {data['correo']} ({data['rol']})")
            return redirect(url_for("admin"))
        except (ValueError, mysql.connector.Error) as err:
            return render_template(
                "admin_account_form.html",
                cuenta=request.form,
                accion="Crear cuenta",
                error=str(err),
            ), 400

    return render_template(
        "admin_account_form.html",
        cuenta={"rol": "usuario"},
        accion="Crear cuenta",
    )


@app.route("/admin/cuentas/<rol>/<int:account_id>/editar", methods=["GET", "POST"])
@login_required("administrador")
def admin_edit_account(rol, account_id):
    if rol not in ("usuario", "administrador"):
        return redirect(url_for("admin"))

    cuenta = get_account(rol, account_id)
    if not cuenta:
        return redirect(url_for("admin"))

    if request.method == "GET":
        log_audit("navegacion", f"Vio pagina: Admin - Editar cuenta ID {account_id} ({rol})")
    if request.method == "POST":
        try:
            data = get_account_form_data(require_password=False)
            update_account(rol, account_id, data)
            log_audit("admin_editar_cuenta", f"Admin edito cuenta ID {account_id}: {data['correo']} ({data['rol']})")
            return redirect(url_for("admin"))
        except (ValueError, mysql.connector.Error) as err:
            form_data = request.form.to_dict()
            form_data["id"] = account_id
            return render_template(
                "admin_account_form.html",
                cuenta=form_data,
                accion="Editar cuenta",
                error=str(err),
            ), 400

    return render_template(
        "admin_account_form.html",
        cuenta=cuenta,
        accion="Editar cuenta",
    )


@app.route("/admin/cuentas/<rol>/<int:account_id>/eliminar", methods=["POST"])
@login_required("administrador")
def admin_delete_account(rol, account_id):
    if rol not in ("usuario", "administrador"):
        return redirect(url_for("admin"))

    try:
        cuenta = get_account(rol, account_id)
        correo_eliminado = cuenta["correo"] if cuenta else f"ID {account_id} (no encontrada)"
        delete_account(rol, account_id)
        log_audit("admin_eliminar_cuenta", f"Admin ({session.get('nombre','?')}) elimino cuenta: {correo_eliminado} ({rol})")
    except (ValueError, mysql.connector.Error) as err:
        try:
            usuarios = list_accounts()
        except mysql.connector.Error:
            usuarios = []
        return render_template("admin.html", usuarios=usuarios, error=str(err)), 400

    return redirect(url_for("admin"))


@app.route("/admin/cuentas/<rol>/<int:account_id>/archivo-recuperacion", methods=["POST"])
@login_required("administrador")
def admin_recovery_file(rol, account_id):
    try:
        content, filename = generate_new_recovery_file(rol, account_id)
        log_audit("admin_generar_recuperacion", f"Admin genero archivo recuperacion para cuenta ID {account_id} ({rol})")
    except (ValueError, mysql.connector.Error) as err:
        try:
            usuarios = list_accounts()
        except mysql.connector.Error:
            usuarios = []
        return render_template("admin.html", usuarios=usuarios, error=str(err)), 400

    return send_recovery_txt(content, filename)


@app.route("/admin/logs", methods=["GET"])
@login_required("administrador")
def admin_logs():
    log_audit("navegacion", "Vio pagina: Admin - Logs de auditoria")
    page = request.args.get("page", 1, type=int)
    por_pagina = 50
    accion_filtro = request.args.get("accion", "").strip()
    usuario_filtro = request.args.get("usuario", "").strip()

    init_database()
    with mysql.connector.connect(**db_config) as conexion:
        cursor = conexion.cursor(dictionary=True)

        where_clauses, params = _build_log_filters(accion_filtro, usuario_filtro)
        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

        cursor.execute(f"SELECT COUNT(*) as total FROM auditoria_logs {where_sql}", params)
        total = cursor.fetchone()["total"]

        offset = (page - 1) * por_pagina
        cursor.execute(
            f"""SELECT id, usuario_id, usuario_nombre, usuario_rol, accion, detalle, ip_address, creado_en
                FROM auditoria_logs {where_sql}
                ORDER BY id DESC LIMIT %s OFFSET %s""",
            params + [por_pagina, offset],
        )
        logs = cursor.fetchall()

        total_paginas = max(1, (total + por_pagina - 1) // por_pagina)

    return render_template(
        "admin_logs.html",
        logs=logs,
        page=page,
        total_paginas=total_paginas,
        accion_filtro=accion_filtro,
        usuario_filtro=usuario_filtro,
    )


def _build_log_filters(accion_filtro, usuario_filtro):
    where_clauses = []
    params = []
    if accion_filtro:
        where_clauses.append("accion LIKE %s")
        params.append(f"%{accion_filtro}%")
    if usuario_filtro:
        where_clauses.append("(usuario_nombre LIKE %s OR usuario_id = %s)")
        params.append(f"%{usuario_filtro}%")
        try:
            params.append(int(usuario_filtro))
        except ValueError:
            params.append(-1)
    return where_clauses, params


@app.route("/admin/logs/pdf", methods=["GET"])
@login_required("administrador")
def admin_logs_pdf():
    from fpdf import FPDF

    log_audit("navegacion", "Descargo: Logs de auditoria en PDF")
    accion_filtro = request.args.get("accion", "").strip()
    usuario_filtro = request.args.get("usuario", "").strip()

    init_database()
    with mysql.connector.connect(**db_config) as conexion:
        cursor = conexion.cursor(dictionary=True)
        where_clauses, params = _build_log_filters(accion_filtro, usuario_filtro)
        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
        cursor.execute(
            f"""SELECT id, usuario_id, usuario_nombre, usuario_rol, accion, detalle, ip_address, creado_en
                FROM auditoria_logs {where_sql}
                ORDER BY id DESC""",
            params,
        )
        logs = cursor.fetchall()

    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, "Nutryzone - Auditoria de Logs", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.set_font("Helvetica", "", 8)
    pdf.cell(0, 6, f"Generado: {time.strftime('%d/%m/%Y %H:%M')}  |  Filtros: accion={accion_filtro or 'todos'}  usuario={usuario_filtro or 'todos'}", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.ln(4)

    col_w = [10, 36, 28, 18, 32, 120, 32]
    headers = ["ID", "Fecha y hora", "Usuario", "Rol", "Accion", "Detalle", "IP"]

    pdf.set_font("Helvetica", "B", 7)
    pdf.set_fill_color(74, 140, 28)
    pdf.set_text_color(255, 255, 255)
    for i, h in enumerate(headers):
        pdf.cell(col_w[i], 7, h, border=1, align="C", fill=True)
    pdf.ln()

    pdf.set_text_color(26, 36, 16)
    pdf.set_font("Helvetica", "", 6)

    for log in logs:
        detalle = (log["detalle"] or "")[:90]
        if pdf.get_y() > 185:
            pdf.add_page()
            pdf.set_font("Helvetica", "B", 7)
            pdf.set_fill_color(74, 140, 28)
            pdf.set_text_color(255, 255, 255)
            for i, h in enumerate(headers):
                pdf.cell(col_w[i], 7, h, border=1, align="C", fill=True)
            pdf.ln()
            pdf.set_text_color(26, 36, 16)
            pdf.set_font("Helvetica", "", 6)

        row = [
            str(log["id"]),
            str(log["creado_en"] or "")[:16],
            log["usuario_nombre"] or "-",
            log["usuario_rol"] or "-",
            (log["accion"] or "")[:20],
            detalle,
            log["ip_address"] or "-",
        ]
        fill = logs.index(log) % 2 == 0
        if fill:
            pdf.set_fill_color(244, 247, 240)
        for i, val in enumerate(row):
            pdf.cell(col_w[i], 5.5, val, border=1, align="C" if i == 0 else "L", fill=fill)
        pdf.ln()

    buf = io.BytesIO()
    pdf.output(buf)
    buf.seek(0)
    return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name="auditoria_nutryzone.pdf")


@app.route("/track", methods=["POST"])
def track_event():
    data = request.get_json(silent=True) or {}
    evento = data.get("evento") or "evento_web"
    detalle = data.get("detalle") or f"sin detalle - {evento}"
    if evento == "click":
        log_audit("click", detalle)
    elif evento == "seccion":
        log_audit("seccion_vista", detalle)
    elif evento == "formulario":
        log_audit("interaccion_form", detalle)
    elif evento == "salir_pagina":
        log_audit("salida_pagina", detalle)
    else:
        log_audit("evento_web", f"{evento}: {detalle}")
    return jsonify({"ok": True})


@app.route("/logout", methods=["POST"])
def logout():
    log_audit("logout", f"Cierre sesion: {session.get('nombre','?')} ({session.get('rol','?')})")
    session.clear()
    return redirect(url_for("login"))


@app.route("/ia", methods=["GET"])
@app.route("/IA", methods=["GET"])
def ia():
    log_audit("navegacion", "Vio pagina: IA")
    return render_template("ia.html")


@app.route("/ia/preguntar", methods=["POST"])
def ia_preguntar():
    data = request.get_json(silent=True) or {}
    pregunta = (data.get("pregunta") or "").strip()

    if not pregunta:
        return jsonify({"error": "Escribe una pregunta para la IA."}), 400

    try:
        contexto = ""
        if "usuario_id" in session and any(
            kw in pregunta.lower() for kw in
            ("hoy", "dia", "historial", "almuerzo", "desayuno", "cena", "bien", "mal", "cambiar", "mejora", "analiza")
        ):
            try:
                import json
                from datetime import datetime
                with mysql.connector.connect(**db_config) as conn:
                    cursor = conn.cursor(dictionary=True)
                    hoy = datetime.now().strftime("%Y-%m-%d")
                    cursor.execute(
                        "SELECT edad, sexo, peso, altura, objetivo FROM usuarios WHERE id = %s",
                        (session["usuario_id"],),
                    )
                    perfil = cursor.fetchone()
                    cursor.execute(
                        """SELECT creado_en, total_calorias
                           FROM registros_comida
                           WHERE usuario_id = %s AND DATE(creado_en) = %s
                           ORDER BY creado_en ASC""",
                        (session["usuario_id"], hoy),
                    )
                    meals = cursor.fetchall()
                if perfil:
                    contexto += f"Perfil: {perfil['edad']} anios, {perfil['sexo']}, {perfil['peso']}kg, objetivo={perfil['objetivo']}. "
                if meals:
                    total = sum(float(m["total_calorias"]) for m in meals)
                    partes = []
                    for m in meals:
                        h = m["creado_en"].hour if hasattr(m["creado_en"], "hour") else 12
                        cat = "desayuno" if 6 <= h < 11 else "almuerzo" if 11 <= h < 15 else "snack" if 15 <= h < 19 else "cena"
                        partes.append(f"{cat}({m['creado_en'].strftime('%H:%M')}): {m['total_calorias']}cal" if hasattr(m['creado_en'], 'strftime') else f"{cat}: {m['total_calorias']}cal")
                    contexto += f"Comidas de hoy ({hoy}): {' | '.join(partes)}. Total: {total:.0f}cal. "
            except Exception:
                pass

        respuesta = preguntar_ia(pregunta, contexto)
    except Exception as err:
        return jsonify({"error": f"No fue posible conectar con la IA: {err}"}), 500

    if not respuesta:
        respuesta = "No puedo acceder a tu historial sin iniciar sesion. Escribe tu pregunta de nuevo."

    log_audit("ia_preguntar", f"Pregunta a IA: {pregunta[:100]}")
    return jsonify({"respuesta": respuesta})


@app.route("/analizar", methods=["GET"])
def analizar_page():
    log_audit("navegacion", "Vio pagina: Analizar comida")
    return render_template("analizar.html")


@app.route("/analizar/foto", methods=["POST"])
def analizar_foto():
    if "foto_top" not in request.files:
        return jsonify({"error": "Envia la foto superior del plato."}), 400

    foto_top = request.files["foto_top"]
    foto_lateral = request.files.get("foto_lateral")

    if not foto_top.filename:
        return jsonify({"error": "Selecciona un archivo de imagen."}), 400

    try:
        resultado = analizar_comida(foto_top, foto_lateral)
        log_audit("analizar_comida", f"Foto analizada: {resultado.get('total_alimentos', 0)} alimentos, {resultado.get('total_calorias', 0)} kcal")
        return jsonify(resultado)
    except Exception as err:
        return jsonify({"error": f"Error al analizar la imagen: {err}"}), 500


@app.route("/analizar/recalcular", methods=["POST"])
def recalcular():
    from gemini_detector import estimar_calorias, estimar_densidad
    data = request.get_json(silent=True) or {}
    segmentos = data.get("segmentos", [])
    for seg in segmentos:
        nombre = (seg.get("nombre_editable") or seg.get("nombre") or "alimento").strip().lower()
        vol = seg.get("volumen_cm3", 0)
        cal, gramos = estimar_calorias(nombre, vol)
        seg["calorias_estimadas"] = cal
        seg["gramos_estimados"] = gramos
        seg["clase"] = nombre
    total = sum(s.get("calorias_estimadas", 0) for s in segmentos)
    return jsonify({"segmentos": segmentos, "total_calorias": round(total, 1)})


@app.route("/analizar/guardar", methods=["POST"])
def guardar_analisis():
    if "usuario_id" not in session:
        return jsonify({"error": "Debes iniciar sesion."}), 401
    data = request.get_json(silent=True) or {}
    segmentos = data.get("segmentos", [])
    total_cal = data.get("total_calorias", 0)
    altura = data.get("altura_estimada_cm")
    import json
    from datetime import datetime
    with mysql.connector.connect(**db_config) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """INSERT INTO registros_comida
               (usuario_id, creado_en, total_calorias, altura_estimada_cm, alimentos)
               VALUES (%s, %s, %s, %s, %s)""",
            (session["usuario_id"], datetime.now(), total_cal, altura, json.dumps(segmentos, default=str)),
        )
        conn.commit()
        registro_id = cursor.lastrowid
    log_audit("guardar_analisis", f"Analisis guardado: {total_cal} kcal, {len(segmentos)} alimentos (registro #{registro_id})")
    return jsonify({"ok": True, "registro_id": registro_id})


@app.route("/perfil/historial", methods=["GET"])
def historial_comidas():
    if "usuario_id" not in session:
        return jsonify({"error": "Debes iniciar sesion."}), 401
    import json
    from datetime import datetime, timezone
    local_tz = datetime.now(timezone.utc).astimezone().tzinfo
    with mysql.connector.connect(**db_config) as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT id, creado_en, total_calorias, altura_estimada_cm, alimentos
               FROM registros_comida WHERE usuario_id = %s
               ORDER BY creado_en DESC LIMIT 50""",
            (session["usuario_id"],),
        )
        rows = cursor.fetchall()
    for r in rows:
        r["alimentos"] = json.loads(r["alimentos"]) if isinstance(r["alimentos"], str) else r["alimentos"]
        if isinstance(r["creado_en"], datetime):
            hora = r["creado_en"].hour
            r["creado_en"] = r["creado_en"].replace(tzinfo=local_tz).isoformat()
        else:
            hora = 12
        if 6 <= hora < 11:
            r["categoria"] = "desayuno"
        elif 11 <= hora < 15:
            r["categoria"] = "almuerzo"
        elif 15 <= hora < 19:
            r["categoria"] = "snack"
        elif 19 <= hora < 23:
            r["categoria"] = "cena"
        else:
            r["categoria"] = "snack"
    return jsonify(rows)


@app.route("/perfil/historial/<int:rid>/eliminar", methods=["POST"])
def eliminar_registro(rid):
    if "usuario_id" not in session:
        return jsonify({"error": "Debes iniciar sesion."}), 401
    with mysql.connector.connect(**db_config) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM registros_comida WHERE id = %s AND usuario_id = %s",
            (rid, session["usuario_id"]),
        )
        conn.commit()
    log_audit("eliminar_registro", f"Registro de comida #{rid} eliminado")
    return jsonify({"ok": True})


@app.route("/analizar/recomendar", methods=["GET"])
def recomendar_calorias():
    if "usuario_id" not in session:
        return jsonify({"error": "Debes iniciar sesion."}), 401

    comida = request.args.get("comida", "almuerzo").strip().lower()
    if comida not in ("desayuno", "almuerzo", "cena", "snack"):
        return jsonify({"error": "Tipo de comida no valido. Usa: desayuno, almuerzo, cena, snack"}), 400

    from datetime import datetime
    with mysql.connector.connect(**db_config) as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT edad, sexo, peso, altura, objetivo FROM usuarios WHERE id = %s",
            (session["usuario_id"],),
        )
        user = cursor.fetchone()
        if not user:
            return jsonify({"error": "Usuario no encontrado."}), 404

        hoy = datetime.now().strftime("%Y-%m-%d")
        cursor.execute(
            """SELECT COALESCE(SUM(total_calorias), 0) as consumidas
               FROM registros_comida
               WHERE usuario_id = %s AND DATE(creado_en) = %s""",
            (session["usuario_id"], hoy),
        )
        row = cursor.fetchone()
        consumidas_hoy = float(row["consumidas"]) if row else 0

    edad = int(user["edad"])
    sexo = str(user["sexo"]).strip().lower()
    peso = float(user["peso"])
    altura_cm = float(user["altura"]) * 100
    objetivo = str(user["objetivo"]).strip().lower()

    bmr = 10 * peso + 6.25 * altura_cm - 5 * edad
    if sexo in ("femenino", "mujer", "female"):
        bmr -= 161
    else:
        bmr += 5

    tdee = bmr * 1.375

    if any(p in objetivo for p in ("perder", "bajar", "grasa", "perd")):
        ajuste = -500
    elif any(p in objetivo for p in ("ganar", "aumentar", "subir")):
        ajuste = 300
    else:
        ajuste = 0

    tdee_ajustado = max(tdee + ajuste, 1200)
    restantes = max(tdee_ajustado - consumidas_hoy, 0)

    porcentajes = {"desayuno": 0.25, "almuerzo": 0.35, "cena": 0.30, "snack": 0.10}
    recomendadas = round(restantes * porcentajes.get(comida, 0.30), 1)

    return jsonify({
        "comida": comida,
        "recomendadas": recomendadas,
        "restantes_hoy": round(restantes, 1),
        "consumidas_hoy": round(consumidas_hoy, 1),
        "tdee_ajustado": round(tdee_ajustado, 1),
        "objetivo": objetivo,
        "bmr": round(bmr, 1),
    })


try:
    init_database()
except Exception:
    pass

if __name__ == "__main__":
    app.run(debug=False)
