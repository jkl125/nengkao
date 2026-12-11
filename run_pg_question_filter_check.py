"""真实 PostgreSQL 题目质量筛选验证：rejected/needs_review 不进入 ok 选题池，历史保留。"""
import json
import pathlib
import shutil
import subprocess
import time

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "docs" / "screenshots" / "question-filter-check-results.json"
DOCKER = shutil.which("docker") or r"C:\Users\jkl\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe"


def env():
    d = {}
    for line in (ROOT / ".tmp_pgtest.env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            d[k.strip()] = v.strip()
    return d


ENV = env()
checks = []


def psql(sql):
    cmd = [DOCKER, "exec", "-e", f"PGPASSWORD={ENV['POSTGRES_PASSWORD']}", "nengkao-pgtest-db-1",
           "psql", "-U", ENV.get("POSTGRES_USER", "nengkao"), "-d", ENV.get("POSTGRES_DB", "nengkao"), "-tAc", sql]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip())
    return p.stdout.strip()


def check(name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def main():
    dist = psql("select quality_status, count(*) from generated_questions group by quality_status order by quality_status")
    check("质量状态分布存在 rejected 与 needs_review", "rejected" in dist and "needs_review" in dist, dist)
    rejected_q11 = psql("select count(*) from generated_questions where quality_status='rejected' and stem like '%这一例子说明运用乘积求导法则时容易犯的错误%'")
    check("Q11 已标记 rejected（历史保留）", rejected_q11 == "1", rejected_q11)
    ok_q11 = psql("select count(*) from generated_questions where quality_status='ok' and stem like '%这一例子说明运用乘积求导法则时容易犯的错误%'")
    check("Q11 不在 ok 选题池（不会进入新练习/新试卷）", ok_q11 == "0", ok_q11)
    ok_euler = psql("select count(*) from generated_questions where quality_status='ok' and stem like '%Euler三类替换%'")
    check("Euler 三题不在 ok 选题池（排除正式演示新试卷）", ok_euler == "0", ok_euler)
    review_euler = psql("select count(*) from generated_questions where quality_status='needs_review' and stem like '%Euler三类替换%'")
    check("Euler 三题保留 needs_review", review_euler == "3", review_euler)
    total = psql("select count(*) from generated_questions")
    ok_total = psql("select count(*) from generated_questions where quality_status='ok'")
    check("ok 池小于全部题量（存在被排除题）", int(ok_total) < int(total), f"ok={ok_total} total={total}")
    out = {
        "startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "distribution": dist,
        "checks": checks,
        "passed": sum(c["ok"] for c in checks),
        "failed": sum(not c["ok"] for c in checks),
        "note": "模拟组卷/补题选题条件为 quality_status='ok'；rejected 与 needs_review 均不进入新试卷；历史题与作答不删除。",
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RESULT {out['passed']} passed, {out['failed']} failed")


if __name__ == "__main__":
    main()