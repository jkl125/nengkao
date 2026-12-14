"""演示本地样例提取。仅使用临时 SQLite 和临时目录，不请求云模型。"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient

def run():
    with TemporaryDirectory(prefix="nengkao-demo-") as folder:
        data = Path(folder)
        os.environ.update(DATABASE_URL="sqlite:///" + (data / "demo.db").as_posix(),
                          PDF_STORAGE_DIR=str(data / "pdfs"), COOKIE_SECURE="0")
        from app.main import app
        from app.db import engine
        pdf = next((Path(__file__).resolve().parents[1] / "docs/materials").glob("A_*.pdf"))
        try:
            with TestClient(app) as client:
                client.get("/api/health").raise_for_status()
                client.post("/api/session").raise_for_status()
                result = client.post("/api/materials/upload",
                                     files={"file": (pdf.name, pdf.read_bytes(), "application/pdf")},
                                     data={"mode": "sample"})
                result.raise_for_status()
                nodes = result.json()["nodes"]
                if not nodes:
                    raise RuntimeError("样例中没有提取到考点")
                print("本地样例模式，未调用 MaaS。", pdf.name, len(nodes), "个考点")
                for n in nodes:
                    print(n.get("title"), "第", n.get("page_no"), "页", n.get("evidence_quote", "")[:55])
        finally:
            engine.dispose()

if __name__ == "__main__":
    run()
