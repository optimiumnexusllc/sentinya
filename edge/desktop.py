"""Sentinya Edge — application de bureau hors ligne.

Une interface graphique servie en local (127.0.0.1) par la bibliothèque standard de Python : aucune dépendance,
aucune connexion requise pour analyser. La synchronisation utilise la clé du poste, qui ne périme pas.
Lancement : python edge/sentinya_edge.py app   (ouvre le navigateur sur http://127.0.0.1:8765)
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import tempfile
import threading
import urllib.error
import urllib.request
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

MAX_UPLOAD = 4 * 1024**3  # 4 Go
UPLOAD_ID = re.compile(r"^[a-f0-9]{32}$")


class Config:
    """Réglages du poste (adresse du serveur, identifiant, clé), lisibles par le seul utilisateur."""

    def __init__(self, path: Path):
        self.path = path
        self.data: dict = {}
        if path.exists():
            try:
                self.data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self.data = {}

    def save(self, **values) -> None:
        self.data.update({k: v for k, v in values.items() if v is not None})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def public(self) -> dict:
        key = self.data.get("device_key") or ""
        return {"api": self.data.get("api", ""), "device_id": self.data.get("device_id"),
                "device_key_set": bool(key), "device_key_hint": f"{key[:9]}…" if key else "",
                "organization": self.data.get("organization"), "sites": self.data.get("sites", [])}


def http_json(method: str, url: str, payload: dict | None, headers: dict, timeout: int = 60) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


class EdgeApp:
    """Logique de l'application, séparée du serveur HTTP pour être testable."""

    def __init__(self, queue, analyze: Callable, home: Path, request: Callable = http_json):
        self.queue = queue
        self.analyze_fn = analyze
        self.home = home
        self.uploads = Path(tempfile.mkdtemp(prefix="sentinya-edge-"))
        self.config = Config(home / "config.json")
        self.request = request

    # --- fichiers ---------------------------------------------------------------
    def store_upload(self, stream, length: int, name: str) -> dict:
        if length <= 0 or length > MAX_UPLOAD:
            raise ValueError("Fichier vide ou trop volumineux")
        uid = secrets.token_hex(16)
        dest = self.uploads / uid
        with dest.open("wb") as f:
            remaining = length
            while remaining:
                chunk = stream.read(min(1 << 20, remaining))
                if not chunk:
                    break
                f.write(chunk)
                remaining -= len(chunk)
        if remaining:
            dest.unlink(missing_ok=True)
            raise ValueError("Envoi interrompu")
        (self.uploads / f"{uid}.name").write_text(name[:200], encoding="utf-8")
        return {"upload_id": uid, "size": length, "name": name}

    def _upload_path(self, uid: str | None) -> Path | None:
        if not uid:
            return None
        if not UPLOAD_ID.match(uid) or not (self.uploads / uid).exists():
            raise ValueError("Fichier introuvable : déposez-le à nouveau")
        return self.uploads / uid

    # --- analyse -----------------------------------------------------------------
    def run_analysis(self, body: dict) -> dict:
        fastq = self._upload_path(body.get("fastq_upload"))
        if not fastq:
            raise ValueError("Déposez un fichier FASTQ")
        code = str(body.get("code") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9._\-/]{1,80}", code):
            raise ValueError("Code d'échantillon invalide (lettres, chiffres, . _ - /)")
        classification = self._upload_path(body.get("classification_upload"))

        def num(v):
            return float(v) if v not in (None, "") else None

        sample = {"code": code, "sample_type": body.get("sample_type") or "water",
                  "site_id": int(body["site_id"]) if body.get("site_id") else None,
                  "latitude": num(body.get("latitude")), "longitude": num(body.get("longitude")),
                  "country": (body.get("country") or None)}
        rec = self.analyze_fn(fastq, body.get("species") or "poultry", sample, classification,
                              platform=body.get("platform") or "nanopore", queue=self.queue)
        for p in (fastq, classification):
            if p:
                p.unlink(missing_ok=True)
                Path(f"{p}.name").unlink(missing_ok=True)
        return rec

    def records(self) -> list[dict]:
        out = []
        for r, synced in self.queue.records():
            out.append({"local_id": r["local_id"], "synced": synced, "analyzed_at": r["analyzed_at"],
                        "sample": r["sample"], "qc": r["qc"], "detections": r["detections"],
                        "local_risk": r.get("local_risk"), "offline_report": r.get("offline_report", "")})
        return list(reversed(out))

    # --- serveur central -----------------------------------------------------------
    def configure(self, body: dict) -> dict:
        api = str(body.get("api") or "").strip().rstrip("/")
        if api and not re.match(r"^https?://", api):
            raise ValueError("L'adresse du serveur doit commencer par http:// ou https://")
        device_id = int(body["device_id"]) if body.get("device_id") else None
        key = (body.get("device_key") or "").strip() or None
        if key and not key.startswith("edge_"):
            raise ValueError("La clé du poste commence par edge_")
        self.config.save(api=api or None, device_id=device_id, device_key=key)
        return self.config.public()

    def check(self) -> dict:
        c = self.config.data
        if not (c.get("api") and c.get("device_id") and c.get("device_key")):
            return {"connected": False, "message": "Poste non configuré"}
        try:
            st = self.request("GET", f"{c['api']}/api/edge/device-status", None,
                              {"X-Device-Id": str(c["device_id"]), "X-Device-Key": c["device_key"]}, 10)
        except urllib.error.HTTPError as e:
            return {"connected": False, "message": "Clé refusée par le serveur" if e.code == 401 else f"Erreur {e.code}"}
        except (urllib.error.URLError, OSError, TimeoutError):
            return {"connected": False, "message": "Hors ligne : les analyses restent sur ce poste"}
        self.config.save(organization=st["organization"], sites=st["sites"])
        return {"connected": True, **st}

    def sync(self) -> dict:
        c = self.config.data
        if not (c.get("api") and c.get("device_id") and c.get("device_key")):
            raise ValueError("Configurez d'abord le serveur et la clé du poste")
        pending = self.queue.pending()
        if not pending:
            return {"created": [], "skipped": [], "deferred": [], "message": "Rien à synchroniser"}
        payload = {"device_id": c["device_id"],
                   "records": [{k: v for k, v in r.items() if k != "local_risk"} for r in pending]}
        try:
            res = self.request("POST", f"{c['api']}/api/edge/device-sync", payload, {"X-Device-Key": c["device_key"]}, 300)
        except urllib.error.HTTPError as e:
            raise ValueError("Clé refusée par le serveur" if e.code == 401 else f"Le serveur a refusé l'envoi ({e.code})")
        except (urllib.error.URLError, OSError, TimeoutError):
            raise ValueError("Serveur injoignable : réessayez quand le réseau revient")
        self.queue.mark_synced(res.get("created", []) + res.get("skipped", []))
        return res

    def close(self) -> None:
        shutil.rmtree(self.uploads, ignore_errors=True)


def make_handler(app: EdgeApp, port: int):
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "SentinyaEdge"

        def log_message(self, *args):
            pass

        def _send(self, status: int, body: bytes, ctype: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self' 'unsafe-inline'; img-src 'self' data:")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, data) -> None:
            self._send(status, json.dumps(data, ensure_ascii=False, default=str).encode(), "application/json")

        def _guard(self) -> bool:
            """Refuse les requêtes venues d'un autre site (rebinding DNS, formulaires piégés)."""
            if self.headers.get("Host") not in allowed_hosts:
                self._json(HTTPStatus.FORBIDDEN, {"detail": "Hôte non autorisé"})
                return False
            if self.command == "POST":
                origin = self.headers.get("Origin")
                if self.headers.get("X-Sentinya-Edge") != "1" or (origin and origin.split("//", 1)[-1] not in allowed_hosts):
                    self._json(HTTPStatus.FORBIDDEN, {"detail": "Requête refusée"})
                    return False
            return True

        def do_GET(self):
            if not self._guard():
                return
            if self.path in ("/", "/index.html"):
                self._send(200, PAGE.encode(), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self._json(200, {"config": app.config.public(), "records": app.records()})
            elif self.path == "/api/check":
                self._json(200, app.check())
            else:
                self._json(404, {"detail": "Introuvable"})

        def do_POST(self):
            if not self._guard():
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if self.path.startswith("/api/upload"):
                    name = urllib.request.unquote(self.headers.get("X-File-Name") or "fichier")
                    self._json(201, app.store_upload(self.rfile, length, name))
                    return
                body = json.loads(self.rfile.read(length) or b"{}") if length else {}
                if self.path == "/api/analyze":
                    self._json(201, app.run_analysis(body))
                elif self.path == "/api/config":
                    self._json(200, app.configure(body))
                elif self.path == "/api/sync":
                    self._json(200, app.sync())
                else:
                    self._json(404, {"detail": "Introuvable"})
            except ValueError as e:
                self._json(422, {"detail": str(e)})
            except Exception as e:  # une erreur d'analyse ne doit pas arrêter l'application
                self._json(500, {"detail": f"Erreur inattendue : {e}"})

    return Handler


def serve(app: EdgeApp, port: int = 8765, open_browser: bool = True) -> None:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app, port))
    url = f"http://127.0.0.1:{port}/"
    print(f"Sentinya Edge est ouvert sur {url} (Ctrl+C pour quitter)")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        app.close()


PAGE = r"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sentinya Edge</title>
<style>
:root{--bg:#03050a;--panel:#0a111d;--line:#1b2638;--ink:#eef4ff;--mute:#8190a8;--neon:#2cf2c0;--violet:#8b5cf6;--amber:#fbbf24;--rose:#fb7185}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 Inter,system-ui,-apple-system,Segoe UI,sans-serif;color:var(--ink);
background:radial-gradient(900px 500px at 90% -10%,rgba(139,92,246,.16),transparent 60%),radial-gradient(800px 500px at -10% 10%,rgba(44,242,192,.12),transparent 60%),var(--bg);min-height:100vh}
header{display:flex;align-items:center;justify-content:space-between;padding:14px 28px;border-bottom:1px solid var(--line);background:rgba(3,5,10,.7);position:sticky;top:0;backdrop-filter:blur(12px);z-index:5}
.brand{display:flex;gap:12px;align-items:center}.brand b{font-size:17px}.brand small{display:block;font:10px ui-monospace,monospace;letter-spacing:.2em;color:var(--neon);text-transform:uppercase}
.pill{display:inline-flex;gap:8px;align-items:center;border:1px solid var(--line);border-radius:999px;padding:5px 12px;font-size:12px;color:#c4cfe2}
.dot{width:8px;height:8px;border-radius:50%;background:var(--amber)}.dot.on{background:var(--neon);box-shadow:0 0 12px var(--neon)}
main{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:22px;padding:24px 28px;max-width:1500px;margin:auto}
@media(max-width:1000px){main{grid-template-columns:1fr}}
.card{background:linear-gradient(180deg,rgba(17,26,42,.75),rgba(10,17,29,.75));border:1px solid var(--line);border-radius:18px;padding:20px;box-shadow:0 20px 40px -24px #000}
h1{font-size:26px;margin:0 0 4px}h2{font-size:16px;margin:0 0 12px}.k{font:11px ui-monospace,monospace;letter-spacing:.2em;text-transform:uppercase;color:var(--neon)}
.mute{color:var(--mute)}label{display:block;font:10px ui-monospace,monospace;letter-spacing:.18em;text-transform:uppercase;color:var(--mute);margin:12px 0 6px}
input,select{width:100%;background:#060a12;border:1px solid var(--line);border-radius:12px;padding:10px 12px;color:var(--ink);font:inherit}
input:focus,select:focus{outline:none;border-color:rgba(44,242,192,.6)}
.row{display:grid;grid-template-columns:1fr 1fr;gap:12px}.row3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px}
button{cursor:pointer;border:0;border-radius:12px;padding:11px 16px;font:600 14px inherit;color:#03050a;background:linear-gradient(90deg,#2cf2c0,#38bdf8)}
button.ghost{background:transparent;color:var(--ink);border:1px solid var(--line)}button:disabled{opacity:.45;cursor:not-allowed}
.drop{border:1.5px dashed rgba(44,242,192,.4);border-radius:16px;padding:22px;text-align:center;color:#c4cfe2;transition:.2s;cursor:pointer}
.drop.over{background:rgba(44,242,192,.07)}.drop b{color:var(--ink)}
.bar{height:6px;border-radius:9px;background:#111a2a;overflow:hidden;margin-top:8px}.bar i{display:block;height:100%;background:linear-gradient(90deg,#2cf2c0,#8b5cf6);width:0}
table{width:100%;border-collapse:collapse}td,th{padding:9px 8px;border-bottom:1px solid var(--line);text-align:left}th{font:10px ui-monospace,monospace;letter-spacing:.18em;color:var(--mute);text-transform:uppercase}
tr.sel{background:rgba(44,242,192,.06)}tbody tr{cursor:pointer}
.chip{font-size:11px;border-radius:999px;padding:2px 9px;border:1px solid var(--line)}.green{color:#6ee7b7}.orange{color:var(--amber)}.red{color:var(--rose)}
pre{white-space:pre-wrap;background:#060a12;border:1px solid var(--line);border-radius:12px;padding:14px;font:12.5px/1.6 ui-monospace,monospace;color:#c4cfe2}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:10px 0}.stat{border:1px solid var(--line);border-radius:12px;padding:10px}.stat b{display:block;font-size:18px}
.msg{margin-top:12px;border-radius:12px;padding:10px 12px;font-size:13px}.ok{background:rgba(44,242,192,.08);border:1px solid rgba(44,242,192,.3)}.err{background:rgba(251,113,133,.08);border:1px solid rgba(251,113,133,.35);color:#fecdd3}
.tabs{display:flex;gap:6px;margin-bottom:14px}.tabs button{padding:7px 12px;font-size:13px}
</style></head><body>
<header><div class="brand"><svg viewBox="0 0 40 40" width="34" height="34"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2cf2c0"/><stop offset="1" stop-color="#8b5cf6"/></linearGradient></defs><circle cx="20" cy="20" r="17" fill="none" stroke="url(#g)" stroke-width="2" opacity=".5"/><circle cx="20" cy="20" r="11" fill="none" stroke="url(#g)" stroke-width="2"/><path d="M14 26c4-2 8-10 12-12M14 14c4 2 8 10 12 12" stroke="url(#g)" stroke-width="2.2" stroke-linecap="round" fill="none"/><circle cx="20" cy="20" r="2.5" fill="#2cf2c0"/></svg>
<div><b>Sentinya Edge</b><small>Laboratoire hors ligne</small></div></div>
<div style="display:flex;gap:8px"><span class="pill" id="conn"><span class="dot"></span>Vérification…</span><span class="pill" id="count">0 en attente</span></div></header>
<main>
<section class="card">
  <div class="k">Nouvelle analyse</div><h1>Analyser un run sur ce poste</h1>
  <p class="mute">Contrôle qualité, détections et risque sont calculés ici, sans Internet. Le résultat est provisoire jusqu'à sa synchronisation et sa relecture.</p>
  <div class="drop" id="dropFastq"><b>Fichier FASTQ</b> (.fastq ou .fastq.gz)<br><span class="mute">Glissez-le ici ou cliquez pour choisir</span><div class="bar"><i id="pFastq"></i></div><div id="nFastq" class="mute"></div></div>
  <input type="file" id="fFastq" hidden>
  <div class="drop" id="dropClass" style="margin-top:10px"><b>Rapport de classification</b> (facultatif, TSV Kraken2 ou EPI2ME)<div class="bar"><i id="pClass"></i></div><div id="nClass" class="mute"></div></div>
  <input type="file" id="fClass" hidden>
  <div class="row"><div><label>Code de l'échantillon</label><input id="code" placeholder="TERRAIN-001"></div>
  <div><label>Type</label><select id="stype"><option value="water">Eau</option><option value="air">Air</option><option value="surface">Surface</option><option value="feces">Fèces</option><option value="swab">Écouvillon</option><option value="tissue">Tissu</option><option value="blood">Sang</option><option value="soil">Sol</option></select></div></div>
  <div class="row"><div><label>Espèce suivie</label><select id="species"><option value="poultry">Volaille</option><option value="shrimp">Crevettes</option><option value="tilapia">Tilapia</option><option value="goat">Caprins</option><option value="cattle">Bovins</option><option value="pig">Porcins</option></select></div>
  <div><label>Site</label><select id="site"><option value="">Aucun site</option></select></div></div>
  <div class="row3"><div><label>Latitude</label><input id="lat" inputmode="decimal"></div><div><label>Longitude</label><input id="lon" inputmode="decimal"></div><div><label>Pays</label><input id="country" maxlength="2" placeholder="CI"></div></div>
  <div style="margin-top:16px;display:flex;gap:10px"><button id="run" disabled>Lancer l'analyse</button></div>
  <div id="runMsg"></div>
</section>
<section style="display:grid;gap:22px;align-content:start">
  <div class="card">
    <div class="tabs"><button class="ghost" data-t="queue">Analyses du poste</button><button class="ghost" data-t="config">Serveur et synchronisation</button></div>
    <div id="t-queue">
      <table><thead><tr><th>Échantillon</th><th>Date</th><th>Risque</th><th>État</th></tr></thead><tbody id="rows"></tbody></table>
      <p class="mute" id="empty">Aucune analyse sur ce poste.</p>
      <div style="margin-top:14px;display:flex;gap:10px;align-items:center"><button id="sync">Synchroniser maintenant</button><span class="mute" id="syncInfo"></span></div>
      <div id="syncMsg"></div>
    </div>
    <div id="t-config" hidden>
      <p class="mute">Créez le poste dans Sentinya (Agent hors ligne → Enregistrer un poste) et recopiez son identifiant et sa clé. La clé reste sur cet ordinateur.</p>
      <label>Adresse du serveur</label><input id="api" placeholder="https://app.sentinya.com">
      <div class="row"><div><label>Identifiant du poste</label><input id="did" inputmode="numeric"></div><div><label>Clé du poste</label><input id="dkey" type="password" placeholder="edge_…"></div></div>
      <div style="margin-top:14px;display:flex;gap:10px"><button id="save">Enregistrer et tester</button></div>
      <div id="cfgMsg"></div>
    </div>
  </div>
  <div class="card" id="detail"><div class="k">Rapport</div><p class="mute">Sélectionnez une analyse.</p></div>
</section>
</main>
<script>
const H={"X-Sentinya-Edge":"1"};let state={records:[],config:{}};let up={fastq:null,classification:null};let sel=null;
const $=id=>document.getElementById(id);const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const RISK={green:["Faible","green"],orange:["Modéré","orange"],red:["Élevé","red"]};
const TYPES={water:"Eau",air:"Air",surface:"Surface",feces:"Fèces",swab:"Écouvillon",tissue:"Tissu",blood:"Sang",soil:"Sol"};
async function j(url,opt={}){const r=await fetch(url,{...opt,headers:{...H,...(opt.headers||{})}});const d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.detail||r.statusText);return d}
function msg(el,text,ok=true){$(el).innerHTML=text?`<div class="msg ${ok?"ok":"err"}">${esc(text)}</div>`:""}
function tab(t){["queue","config"].forEach(x=>{$("t-"+x).hidden=x!==t});document.querySelectorAll("[data-t]").forEach(b=>b.classList.toggle("ghost",b.dataset.t!==t))}
document.querySelectorAll("[data-t]").forEach(b=>b.onclick=()=>tab(b.dataset.t));tab("queue");
function upload(kind,file){const xhr=new XMLHttpRequest();const bar=kind==="fastq"?"pFastq":"pClass";const lbl=kind==="fastq"?"nFastq":"nClass";
 xhr.open("POST","/api/upload");xhr.setRequestHeader("X-Sentinya-Edge","1");xhr.setRequestHeader("X-File-Name",encodeURIComponent(file.name));
 xhr.upload.onprogress=e=>{if(e.lengthComputable)$(bar).style.width=(100*e.loaded/e.total)+"%"};
 xhr.onload=()=>{const d=JSON.parse(xhr.responseText||"{}");if(xhr.status<300){up[kind]=d.upload_id;$(lbl).textContent=`${file.name} · ${(file.size/1048576).toFixed(1)} Mo`;$("run").disabled=!up.fastq}else{$(lbl).textContent=d.detail||"Échec"}};
 xhr.send(file)}
for(const [kind,drop,input] of [["fastq","dropFastq","fFastq"],["classification","dropClass","fClass"]]){
 $(drop).onclick=()=>$(input).click();$(input).onchange=e=>e.target.files[0]&&upload(kind,e.target.files[0]);
 $(drop).ondragover=e=>{e.preventDefault();$(drop).classList.add("over")};$(drop).ondragleave=()=>$(drop).classList.remove("over");
 $(drop).ondrop=e=>{e.preventDefault();$(drop).classList.remove("over");e.dataTransfer.files[0]&&upload(kind,e.dataTransfer.files[0])}}
$("run").onclick=async()=>{$("run").disabled=true;msg("runMsg","Analyse en cours…");
 try{const r=await j("/api/analyze",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({fastq_upload:up.fastq,classification_upload:up.classification,
  code:$("code").value,sample_type:$("stype").value,species:$("species").value,site_id:$("site").value,latitude:$("lat").value,longitude:$("lon").value,country:$("country").value.toUpperCase()})});
  msg("runMsg",`Analyse enregistrée sur le poste (${r.local_id}).`);up={fastq:null,classification:null};["pFastq","pClass"].forEach(x=>$(x).style.width="0");["nFastq","nClass"].forEach(x=>$(x).textContent="");sel=r.local_id;await load()}
 catch(e){msg("runMsg",e.message,false)}finally{$("run").disabled=!up.fastq}};
function render(){const rows=state.records;$("empty").hidden=rows.length>0;const pend=rows.filter(r=>!r.synced).length;$("count").textContent=`${pend} en attente`;
 $("rows").innerHTML=rows.map(r=>{const k=RISK[r.local_risk?.level]||["—",""];return `<tr data-id="${esc(r.local_id)}" class="${r.local_id===sel?"sel":""}"><td><b>${esc(r.sample.code)}</b><br><span class="mute">${esc(TYPES[r.sample.sample_type]||r.sample.sample_type)}</span></td><td>${new Date(r.analyzed_at).toLocaleString("fr-FR")}</td><td><span class="chip ${k[1]}">${k[0]} · ${r.local_risk?.score??"—"}</span></td><td>${r.synced?'<span class="chip green">Synchronisée</span>':'<span class="chip orange">En attente</span>'}</td></tr>`}).join("");
 document.querySelectorAll("#rows tr").forEach(tr=>tr.onclick=()=>{sel=tr.dataset.id;render()});
 const r=rows.find(x=>x.local_id===sel);if(r){const q=r.qc||{};$("detail").innerHTML=`<div class="k">Rapport hors ligne</div><h2>${esc(r.sample.code)}</h2>
  <div class="stats"><div class="stat"><span class="mute">Lectures</span><b>${esc(q.n_reads)}</b></div><div class="stat"><span class="mute">Phred</span><b>${esc(q.mean_quality)}</b></div><div class="stat"><span class="mute">N50</span><b>${esc(q.n50)}</b></div><div class="stat"><span class="mute">Qualité</span><b class="${q.passed?"green":"orange"}">${q.passed?"Conforme":"À vérifier"}</b></div></div>
  ${r.detections.length?`<table><thead><tr><th>Cible</th><th>Abondance</th><th>Confiance</th></tr></thead><tbody>${r.detections.map(d=>`<tr><td>${esc(d.target)}${d.notifiable?' <span class="chip red">réglementé</span>':""}</td><td>${(d.relative_abundance*100).toFixed(2)} %</td><td>${Math.round(d.confidence*100)} %</td></tr>`).join("")}</tbody></table>`:""}
  <pre>${esc(r.offline_report)}</pre>`}
 const c=state.config;$("api").value=c.api||"";$("did").value=c.device_id||"";$("dkey").placeholder=c.device_key_set?`${c.device_key_hint} (enregistrée)`:"edge_…";
 const sites=c.sites||[];const cur=$("site").value;$("site").innerHTML='<option value="">Aucun site</option>'+sites.map(s=>`<option value="${s.id}">${esc(s.name)}</option>`).join("");$("site").value=cur;
 $("syncInfo").textContent=c.organization?`Organisation : ${c.organization.name}`:""}
async function load(){state=await j("/api/state");render()}
async function check(){try{const c=await j("/api/check");$("conn").innerHTML=`<span class="dot ${c.connected?"on":""}"></span>${esc(c.connected?"Connecté · "+c.organization.name:c.message)}`;if(c.connected)await load()}catch(e){}}
$("sync").onclick=async()=>{$("sync").disabled=true;msg("syncMsg","Synchronisation…");try{const r=await j("/api/sync",{method:"POST"});
 msg("syncMsg",r.message||`${r.created.length} envoyée(s), ${r.skipped.length} déjà reçue(s)${r.deferred.length?`, ${r.deferred.length} en attente de crédits`:""}.`);await load()}catch(e){msg("syncMsg",e.message,false)}finally{$("sync").disabled=false}};
$("save").onclick=async()=>{try{await j("/api/config",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({api:$("api").value,device_id:$("did").value,device_key:$("dkey").value})});$("dkey").value="";
 const c=await j("/api/check");msg("cfgMsg",c.connected?`Connecté à ${c.organization.name} (${c.organization.credits} crédits).`:c.message,c.connected);await load();check()}catch(e){msg("cfgMsg",e.message,false)}};
load();check();setInterval(check,30000);
</script></body></html>"""
