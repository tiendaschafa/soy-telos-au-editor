from flask import Flask, request, jsonify, send_from_directory
import requests
import os

app = Flask(__name__, static_folder=".")

API = "https://soy-telos-au.fandom.com/api.php"
session = requests.Session()
session.headers.update({"User-Agent": "SoyTeloAUEditor/1.0"})

def connect():
    username = os.environ.get("WIKI_USERNAME")
    password = os.environ.get("WIKI_PASSWORD")

    if not username or not password:
        raise RuntimeError("Faltan las credenciales de Fandom.")

    token = session.get(API, params={
        "action": "query", "meta": "tokens",
        "type": "login", "format": "json"
    }).json()["query"]["tokens"]["logintoken"]

    result = session.post(API, data={
        "action": "login",
        "lgname": username,
        "lgpassword": password,
        "lgtoken": token,
        "format": "json"
    }).json()

    if result.get("login", {}).get("result") != "Success":
        raise RuntimeError("No se pudo iniciar sesión en Fandom.")

def csrf_token():
    return session.get(API, params={
        "action": "query",
        "meta": "tokens",
        "format": "json"
    }).json()["query"]["tokens"]["csrftoken"]

connect()

@app.get("/")
def home():
    return send_from_directory(".", "index.html")

@app.get("/api/status")
def status():
    return jsonify(connected=True, wiki="soy-telos-au.fandom.com")

@app.get("/api/page")
def get_page():
    title = request.args.get("title", "").strip()
    if not title:
        return jsonify(error="Falta el título."), 400

    data = session.get(API, params={
        "action": "query",
        "prop": "revisions",
        "titles": title,
        "rvprop": "content",
        "rvslots": "main",
        "format": "json"
    }).json()

    page = next(iter(data["query"]["pages"].values()))

    if "missing" in page:
        return jsonify(error="La página no existe."), 404

    content = page["revisions"][0]["slots"]["main"]["content"]
    return jsonify(title=page["title"], content=content)

@app.post("/api/save")
def save_page():
    data = request.get_json(silent=True) or {}
    title = data.get("title", "").strip()
    content = data.get("content")

    if not title or not isinstance(content, str):
        return jsonify(error="Falta el título o el contenido."), 400

    if data.get("confirm") is not True:
        return jsonify(error="Se necesita confirmación."), 400

    result = session.post(API, data={
        "action": "edit",
        "title": title,
        "text": content,
        "summary": data.get("summary", "Edición desde Soy Telo's AU Editor"),
        "token": csrf_token(),
        "format": "json"
    }).json()

    if result.get("edit", {}).get("result") != "Success":
        return jsonify(error="Fandom rechazó la edición."), 400

    return jsonify(success=True, message="Cambios publicados.")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
