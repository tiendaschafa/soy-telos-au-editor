from flask import Flask, request, jsonify, session, redirect, send_from_directory
from functools import wraps
import requests
import os
import secrets
import hmac

app = Flask(__name__, static_folder=".")
app.secret_key = os.environ["SECRET_KEY"]

app.config.update(
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax"
)

API = "https://soy-telos-au.fandom.com/api.php"
EDITOR_PASSWORD = os.environ["EDITOR_PASSWORD"]

wiki = requests.Session()
wiki.headers.update({"User-Agent": "SoyTeloAUEditor/1.0"})

def connect():
    username = os.environ["WIKI_USERNAME"]
    password = os.environ["WIKI_PASSWORD"]

    token = wiki.get(API, params={
        "action": "query",
        "meta": "tokens",
        "type": "login",
        "format": "json"
    }).json()["query"]["tokens"]["logintoken"]

    result = wiki.post(API, data={
        "action": "login",
        "lgname": username,
        "lgpassword": password,
        "lgtoken": token,
        "format": "json"
    }).json()

    if result.get("login", {}).get("result") != "Success":
        raise RuntimeError("Error de inicio de sesión en Fandom")

connect()

def protected(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("authenticated"):
            return jsonify(error="Acceso no autorizado"), 401
        return fn(*args, **kwargs)
    return wrapper

@app.get("/login")
def login_page():
    return """
    <h2>Soy Telo's AU Editor</h2>
    <form method="post" action="/login">
    <input type="password" name="password" placeholder="Contraseña de acceso" required>
    <button>Entrar</button>
    </form>
    """

@app.post("/login")
def login():
    password = request.form.get("password", "")
    if hmac.compare_digest(password, EDITOR_PASSWORD):
        session.clear()
        session["authenticated"] = True
        return redirect("/")
    return "Contraseña incorrecta", 401

@app.post("/logout")
@protected
def logout():
    session.clear()
    return jsonify(success=True)

@app.get("/health")
def health():
    return jsonify(status="online")

@app.get("/")
@protected
def home():
    return send_from_directory(".", "index.html")

@app.get("/api/status")
@protected
def status():
    return jsonify(connected=True, wiki="soy-telos-au.fandom.com")

@app.get("/api/page")
@protected
def get_page():
    title = request.args.get("title", "").strip()
    if not title:
        return jsonify(error="Falta el título"), 400

    data = wiki.get(API, params={
        "action": "query",
        "prop": "revisions",
        "titles": title,
        "rvprop": "content",
        "rvslots": "main",
        "format": "json"
    }).json()

    page = next(iter(data["query"]["pages"].values()))

    if "missing" in page:
        return jsonify(error="Página no encontrada"), 404

    content = page["revisions"][0]["slots"]["main"]["content"]
    return jsonify(title=page["title"], content=content)

@app.get("/api/history")
@protected
def history():
    title = request.args.get("title", "").strip()
    if not title:
        return jsonify(error="Falta el título"), 400

    data = wiki.get(API, params={
        "action": "query",
        "prop": "revisions",
        "titles": title,
        "rvprop": "timestamp|user|comment",
        "rvlimit": 20,
        "format": "json"
    }).json()

    page = next(iter(data["query"]["pages"].values()))
    return jsonify(revisions=page.get("revisions", []))

@app.post("/api/save")
@protected
def save_page():
    data = request.get_json(silent=True) or {}
    title = data.get("title", "").strip()
    content = data.get("content")

    if not title or not isinstance(content, str):
        return jsonify(error="Falta el título o el contenido"), 400

    if data.get("confirm") is not True:
        return jsonify(error="Confirma la publicación"), 400

    token = wiki.get(API, params={
        "action": "query",
        "meta": "tokens",
        "format": "json"
    }).json()["query"]["tokens"]["csrftoken"]

    result = wiki.post(API, data={
        "action": "edit",
        "title": title,
        "text": content,
        "summary": data.get("summary", "Edición desde Soy Telo's AU Editor"),
        "token": token,
        "format": "json"
    }).json()

    if result.get("edit", {}).get("result") != "Success":
        return jsonify(error="Fandom rechazó la edición"), 400

    return jsonify(success=True, message="Cambios publicados")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
