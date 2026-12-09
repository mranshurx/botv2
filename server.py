import asyncio, json, os, shutil, sys, time, uuid
from collections import deque
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse
import uvicorn

BOT    = Path(os.environ.get("BOT_DIR", "./bot")).resolve()
WORK   = Path(os.environ.get("WORK_DIR", "./jobs")).resolve()
SECRET = os.environ["SHARED_SECRET"]
MAXW   = int(os.environ.get("MAX_WORKERS", "8"))
WATCH  = float(os.environ.get("MATCH_MINUTES", "26")) * 60

WORK.mkdir(parents=True, exist_ok=True)
app = FastAPI()
sem = asyncio.Semaphore(MAXW)
jobs = {}

MAKE = """
import json, os, ariyan_reg as R
n, clan, region = int(os.environ["N"]), os.environ["CLAN"], os.environ["REGION"]
out = []
for _ in range(n * 3):
    if len(out) >= n: break
    a = R.create_one(region)
    if not a: continue
    if clan: a["clan_id"] = clan
    out.append(a)
print(f"created {len(out)}/{n} accounts", flush=True)
open("accounts.json", "w").write(json.dumps(out, ensure_ascii=False))
"""

def need(auth): 
    if auth != SECRET: raise HTTPException(401, "bad auth")

def job_dir(jid):
    d = WORK / jid
    try:
        shutil.copytree(BOT, d, copy_function=os.link)
    except OSError:
        shutil.copytree(BOT, d)
    for f in d.glob("*.json"): f.unlink()
    shutil.rmtree(d / "teams", ignore_errors=True)
    (d / "teams").mkdir()
    return d

def push(j, line):
    j["log"].append(line)
    for q in list(j["subs"]):
        try: q.put_nowait(line)
        except asyncio.QueueFull: pass

async def pump(proc, j):
    while True:
        raw = await proc.stdout.readline()
        if not raw: break
        line = raw.decode("utf-8", "replace").rstrip()
        if not line: continue
        push(j, line)
        if "GLORY +" in line:
            j["glory"] += 1
            if j["glory"] >= j["target"]:
                push(j, f"--- target reached ({j['target']}), stopping ---")
                try: proc.kill()
                except ProcessLookupError: pass
                return

async def run(jid):
    j = jobs[jid]
    async with sem:
        j["status"] = "running"
        d = job_dir(jid)
        env = {**os.environ, "N": str(j["accounts"]), "CLAN": j["clan"], "REGION": j["region"]}
        try:
            push(j, f"creating {j['accounts']} accounts…")
            p = await asyncio.create_subprocess_exec(sys.executable, "-c", MAKE, cwd=d, env=env,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            await asyncio.wait_for(p.wait(), timeout=600)
            if not (d / "accounts.json").exists():
                raise RuntimeError("account creation failed")
            push(j, "accounts ready, starting squad…")
            p = await asyncio.create_subprocess_exec(sys.executable, "main3.py", "--autoload", cwd=d, env=env,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            try:
                await asyncio.wait_for(pump(p, j), timeout=WATCH * j["matches"] + 420)
            finally:
                if p.returncode is None: p.kill()
            j["status"] = "done"
        except asyncio.TimeoutError:
            push(j, "--- timeout ---"); j["status"] = "failed"
        except Exception as e:
            push(j, f"--- error: {e} ---"); j["status"] = "failed"
        finally:
            try:
                j["glory"] = json.loads((d / "glory.json").read_text()).get("glory", j["glory"])
            except Exception: pass
            push(j, f"--- finished, glory={j['glory']} ---")
            for q in list(j["subs"]): q.put_nowait(None)

@app.post("/api/jobs")
async def create(body: dict, x_auth: str = Header("")):
    need(x_auth)
    if sum(1 for x in jobs.values() if x["status"] in ("queued","running")) >= 40:
        raise HTTPException(429, "queue full")
    acc = max(1, min(8, int(body.get("accounts") or 4)))
    m   = max(1, min(20, int(body.get("matches") or 3)))
    jid = uuid.uuid4().hex[:8]
    jobs[jid] = {"id":jid, "status":"queued", "region":str(body.get("region","IND"))[:3].upper(),
                 "clan":str(body.get("clan",""))[:20], "accounts":acc, "matches":m,
                 "target":acc*m, "glory":0, "log":deque(maxlen=4000), "subs":set(), "at":time.time()}
    asyncio.create_task(run(jid))
    return {"id": jid}

@app.get("/api/jobs")
async def list_jobs(x_auth: str = Header("")):
    need(x_auth)
    return [{k:j[k] for k in ("id","status","region","accounts","matches","glory")}
            for j in sorted(jobs.values(), key=lambda x:-x["at"])][:50]

@app.get("/api/jobs/{jid}/stream")
async def stream(jid: str, x_auth: str = Header("")):
    need(x_auth)
    j = jobs.get(jid) or HTTPException(404)
    if jid not in jobs: raise HTTPException(404)
    q = asyncio.Queue(maxsize=2000)
    async def gen():
        for line in list(j["log"]): yield f"data: {line}\n\n"
        if j["status"] in ("done","failed"):
            yield "data: --- end ---\n\n"; return
        j["subs"].add(q)
        try:
            while True:
                line = await q.get()
                if line is None: yield "data: --- end ---\n\n"; return
                yield f"data: {line}\n\n"
        finally: j["subs"].discard(q)
    return StreamingResponse(gen(), media_type="text/event-stream",
        headers={"cache-control":"no-cache","x-accel-buffering":"no"})

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
