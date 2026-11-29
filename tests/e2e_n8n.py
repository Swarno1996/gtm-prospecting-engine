"""End to end: the n8n workflows in n8n/ run in a real n8n against the engine server.

    N8N_BIN=/path/to/node_modules/.bin/n8n python tests/e2e_n8n.py

Starts `python -m gtm serve` in mock mode on a free port, imports workflows 01, 02 and 03 into a
throwaway n8n home, replaces only what cannot run offline (schedule and webhook triggers become
a manual start, Gmail and Respond become No Op), runs them and checks what reached the engine.
Not part of `pytest`: it needs a local n8n (npm install n8n) and takes about a minute.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 18787
SECRET = "e2e-secret"
ENGINE = f"http://127.0.0.1:{PORT}"
CRED = {"id": "e2eGtmSecret0001", "name": "X-GTM-Secret", "type": "httpHeaderAuth", "data": {"name": "X-GTM-Secret", "value": SECRET}}
IDS = {"01_scheduled_prospecting.json": "e2ePe01Prospect1", "02_dialfire_call_outcome.json": "e2ePe02Dialfire1",
       "03_daily_funnel_digest.json": "e2ePe03Digest001"}
SILENT = ("gmail", "respondToWebhook")


def engine_get(path):
    req = urllib.request.Request(ENGINE + path, headers={"X-GTM-Secret": SECRET})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def make_copy(fname, fixture=None):
    wf = json.loads((ROOT / "n8n" / fname).read_text())
    start_into = None
    for n in wf["nodes"]:
        t = n["type"].split(".")[-1]
        p = n["parameters"]
        if n["name"] == "Config":
            for a in p["assignments"]["assignments"]:
                if a["name"] == "engineUrl":
                    a["value"] = ENGINE
        if p.get("genericAuthType") == "httpHeaderAuth":
            n["credentials"] = {"httpHeaderAuth": {"id": CRED["id"], "name": CRED["name"]}}
        if t == "scheduleTrigger":
            n.update({"type": "n8n-nodes-base.manualTrigger", "typeVersion": 1, "parameters": {}})
        elif t == "webhook":
            n.update({"type": "n8n-nodes-base.code", "typeVersion": 2,
                      "parameters": {"jsCode": f"return [{{ json: {json.dumps(fixture)} }}];"}})
            start_into = n["name"]
        elif t in SILENT:
            n.update({"type": "n8n-nodes-base.noOp", "typeVersion": 1, "parameters": {}})
    if start_into:
        wf["nodes"].append({"id": "e2e-start", "name": "E2E run", "type": "n8n-nodes-base.manualTrigger",
                            "typeVersion": 1, "position": [0, 0], "parameters": {}})
        wf["connections"]["E2E run"] = {"main": [[{"node": start_into, "type": "main", "index": 0}]]}
    wf["tags"] = []  # the CLI importer creates shared tags twice; tags are not under test
    wf["id"] = IDS[fname]
    wf["active"] = False
    return wf


def run(cmd, env):
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)}\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
    return r.stdout + "\n" + r.stderr


def node_output(stdout, node):
    marker = "=" * 36
    if marker not in stdout:
        raise RuntimeError(stdout[-2000:])
    data, _ = json.JSONDecoder().raw_decode(stdout.split(marker, 1)[1].lstrip())
    rd = data.get("data", data).get("resultData", {}).get("runData", {})
    return [i["json"] for r in rd.get(node, []) for i in (r["data"]["main"][0] or [])]


def main() -> int:
    n8n = os.environ.get("N8N_BIN") or shutil.which("n8n")
    if not n8n:
        print("set N8N_BIN to a local n8n binary")
        return 2
    state = tempfile.mkdtemp(prefix="gtm-e2e-state-")
    home = tempfile.mkdtemp(prefix="gtm-e2e-n8n-")
    srv_env = dict(os.environ, GTM_SERVER_SECRET=SECRET, GTM_STATE_DIR=state)
    srv = subprocess.Popen([sys.executable, "-m", "gtm", "serve", "--host", "127.0.0.1", "--port", str(PORT)],
                           cwd=ROOT, env=srv_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                engine_get("/health")
                break
            except Exception:
                time.sleep(0.2)
        env = dict(os.environ, N8N_USER_FOLDER=home, N8N_DIAGNOSTICS_ENABLED="false",
                   N8N_ENFORCE_SETTINGS_FILE_PERMISSIONS="false")
        wdir = Path(home) / "wf"
        wdir.mkdir()
        fixture = {"body": {"crm_contact_id": "PLACEHOLDER", "$status": "nicht_erreicht", "$call_id": "e2e-call-1"}}
        failures = []

        def expect(cond, msg):
            print(("PASS  " if cond else "FAIL  ") + msg)
            if not cond:
                failures.append(msg)

        cfile = Path(home) / "creds.json"
        cfile.write_text(json.dumps([CRED]))
        run([n8n, "import:credentials", f"--input={cfile}"], env)
        for f in ("01_scheduled_prospecting.json", "03_daily_funnel_digest.json"):
            (wdir / f).write_text(json.dumps(make_copy(f)))
        run([n8n, "import:workflow", "--separate", f"--input={wdir}"], env)

        out = node_output(run([n8n, "execute", f"--id={IDS['01_scheduled_prospecting.json']}"], env), "Build summary")[0]
        expect(not out["alert"] and "new contacts" in out["subject"], f"01 first run creates contacts: {out['subject']}")
        out = node_output(run([n8n, "execute", f"--id={IDS['01_scheduled_prospecting.json']}"], env), "Build summary")[0]
        expect(out["alert"] and out["subject"].startswith("ALERT"), f"01 second run changes nothing and raises the ALERT: {out['subject']}")

        acct = engine_get("/lookup?q=hansa-fracht.example")
        contact_id = acct["contacts"][0]["id"]
        fixture["body"]["crm_contact_id"] = contact_id
        w2dir = Path(home) / "wf2"
        w2dir.mkdir()
        (w2dir / "02.json").write_text(json.dumps(make_copy("02_dialfire_call_outcome.json", fixture)))
        run([n8n, "import:workflow", "--separate", f"--input={w2dir}"], env)
        stdout = run([n8n, "execute", f"--id={IDS['02_dialfire_call_outcome.json']}"], env)
        mapped = node_output(stdout, "Map Dialfire fields")[0]
        expect(mapped.get("outcome") == "no_answer", "02 maps the Dialfire status after the Config node")
        written = node_output(stdout, "Write outcome to CRM")[0]
        expect(bool(written.get("actions")), f"02 engine wrote the outcome: {written.get('actions')}")
        after = engine_get("/lookup?q=hansa-fracht.example")
        tasks = [t for t in after.get("open_tasks", []) if contact_id in json.dumps(t)]
        expect(len(tasks) >= 1, f"02 retry task exists for {contact_id}")

        out = node_output(run([n8n, "execute", f"--id={IDS['03_daily_funnel_digest.json']}"], env), "Format digest")[0]
        expect("GTM funnel" in out["subject"] and not out["subject"].startswith("ALERT"), f"03 digest: {out['subject']}")
        print(f"\n{'all passed' if not failures else str(len(failures)) + ' failed'}")
        return 1 if failures else 0
    finally:
        srv.terminate()


if __name__ == "__main__":
    sys.exit(main())
