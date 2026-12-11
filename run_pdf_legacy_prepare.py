import json
import pathlib
import sqlite3

import httpx

BASE = "http://127.0.0.1:5173"
A_FILE = pathlib.Path("docs/materials/A_由两点求一次函数式.pdf")
DB = pathlib.Path("backend/nengkao_dev.db")

client = httpx.Client(base_url=BASE, timeout=120, follow_redirects=True)
client.post("/api/session")
suffix = str(int(__import__("time").time()))
username = f"pdf_legacy_{suffix}"
password = f"Passw0rd!{suffix}"
reg = client.post("/api/auth/register", json={"username": username, "password": password, "migrate_guest": False})
assert reg.status_code == 200, reg.text
with A_FILE.open("rb") as fh:
    up = client.post("/api/materials/upload", files={"file": (A_FILE.name, fh, "application/pdf")}, data={"mode": "sample"})
assert up.status_code == 200, up.text
state = up.json()
mid = state["material"]["id"]
token = client.cookies.get("nengkao_sid")
assert token

conn = sqlite3.connect(str(DB))
try:
    conn.execute("UPDATE materials SET source_key=NULL, source_size=NULL, source_saved_at=NULL WHERE id=?", (mid,))
    conn.commit()
finally:
    conn.close()

pathlib.Path(".tmp_pdf_legacy_ids.json").write_text(json.dumps({"mid": mid, "username": username}), encoding="utf-8")
pathlib.Path(".tmp_pdf_legacy_token.txt").write_text(token, encoding="utf-8")
client.close()
print("LEGACY_READY", mid)