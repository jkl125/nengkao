"""标记历史题目质量状态：确认错误题→rejected（不再进入新模拟卷），未核对题→needs_review。"""
import json
import pathlib
import shutil
import subprocess
import time

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "docs" / "screenshots" / "question-quality-mark-results.json"
DOCKER = shutil.which("docker") or r"C:\Users\jkl\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe"


def env():
    d = {}
    for line in (ROOT / ".tmp_pgtest.env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            d[k.strip()] = v.strip()
    return d


ENV = env()


def psql(sql):
    cmd = [DOCKER, "exec", "-e", f"PGPASSWORD={ENV['POSTGRES_PASSWORD']}", "nengkao-pgtest-db-1",
           "psql", "-U", ENV.get("POSTGRES_USER", "nengkao"), "-d", ENV.get("POSTGRES_DB", "nengkao"), "-tAc", sql]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip())
    return p.stdout.strip()


def main():
    q11 = "这一例子说明运用乘积求导法则时容易犯的错误"
    euler = "Euler三类替换"
    r1 = psql(f"update generated_questions set quality_status='rejected' where stem like '%{q11}%' and quality_status='ok'")
    r2 = psql(f"update generated_questions set quality_status='needs_review' where stem like '%{euler}%' and quality_status='ok'")
    counts = psql("select quality_status, count(*) from generated_questions group by quality_status order by quality_status")
    out = {
        "startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "rejected_q11_update": r1,
        "needs_review_euler_update": r2,
        "counts": counts,
        "note": "确认 Q11 答案/解析矛盾（应选“把乘积的导数当成导数的乘积”，原标 A）→ rejected；Euler 三题未核对正确答案 → needs_review，保留历史。",
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()