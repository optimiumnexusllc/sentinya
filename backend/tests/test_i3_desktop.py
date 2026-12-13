"""I3 — application de bureau hors ligne : analyse locale, synchronisation par clé de poste, protections HTTP."""
import importlib.util
import io
import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from tests.conftest import register
from tests.test_science import make_fastq

ROOT = Path(__file__).resolve().parents[2]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


edge = _load("sentinya_edge_i3", ROOT / "edge" / "sentinya_edge.py")
desktop = _load("sentinya_desktop", ROOT / "edge" / "desktop.py")


def _bridge(client):
    """Fait passer les appels réseau de l'application par le client de test de l'API."""
    def request(method, url, payload, headers, timeout=60):
        path = url.replace("http://serveur", "")
        r = client.request(method, path, json=payload, headers=headers)
        if r.status_code >= 400:
            raise urllib.error.HTTPError(url, r.status_code, r.text, {}, io.BytesIO(r.content))
        return r.json()
    return request


def _app(client, tmp_path):
    q = edge.LocalQueue(tmp_path / "queue.db")
    return desktop.EdgeApp(q, edge.analyze, tmp_path, request=_bridge(client))


def test_desktop_analyze_configure_and_sync_with_device_key(client, tmp_path):
    h = register(client, "bureau@example.com", org="Labo Bureau", country="SN")
    site = client.post("/api/surveillance/sites", headers=h, json={"name": "Station Dakar", "species": "poultry"}).json()
    dev = client.post("/api/edge/devices", headers=h, json={"name": "PC MinION"}).json()
    app = _app(client, tmp_path)

    assert app.check() == {"connected": False, "message": "Poste non configuré"}
    for bad in ({"api": "ftp://x"}, {"device_key": "abc"}):
        try:
            app.configure(bad)
            raise AssertionError("aurait dû refuser")
        except ValueError:
            pass
    cfg = app.configure({"api": "http://serveur/", "device_id": dev["id"], "device_key": dev["device_key"]})
    assert cfg["device_key_set"] and "device_key" not in cfg and cfg["api"] == "http://serveur"
    st = app.check()
    assert st["connected"] and st["organization"]["name"] == "Labo Bureau"
    assert app.config.public()["sites"][0]["name"] == "Station Dakar"

    data = make_fastq(1200, 450)
    fq = app.store_upload(io.BytesIO(data), len(data), "run.fastq")
    cls_bytes = b"Influenza A virus (H5)\t90\nEscherichia coli\t4000\n"
    cl = app.store_upload(io.BytesIO(cls_bytes), len(cls_bytes), "class.tsv")
    try:
        app.run_analysis({"fastq_upload": fq["upload_id"], "code": "mauvais code !"})
        raise AssertionError("code invalide accepté")
    except ValueError:
        pass
    rec = app.run_analysis({"fastq_upload": fq["upload_id"], "classification_upload": cl["upload_id"], "code": "DKR-001",
                            "sample_type": "air", "species": "poultry", "site_id": str(site["id"]),
                            "latitude": "14.69", "longitude": "-17.44", "country": "SN"})
    assert rec["detections"][0]["notifiable"] and rec["sample"]["latitude"] == 14.69
    assert not (app.uploads / fq["upload_id"]).exists()
    assert app.records()[0]["synced"] is False

    res = app.sync()
    assert res["created"] == [rec["local_id"]]
    assert app.records()[0]["synced"] is True
    assert app.sync()["message"] == "Rien à synchroniser"

    samples = client.get("/api/samples", headers=h).json()
    assert any(s["code"] == "DKR-001" for s in samples)

    client.delete(f"/api/edge/devices/{dev['id']}", headers=h)
    assert app.check() == {"connected": False, "message": "Clé refusée par le serveur"}
    assert client.get("/api/edge/devices", headers=h).json()[0]["active"] is False
    app.close()


def test_local_server_rejects_foreign_requests(client, tmp_path):
    app = _app(client, tmp_path)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), desktop.make_handler(app, 0))
    port = httpd.server_address[1]
    httpd.RequestHandlerClass = desktop.make_handler(app, port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(path, method="GET", headers=None, data=None):
        req = urllib.request.Request(base + path, method=method, headers=headers or {}, data=data)
        try:
            with opener.open(req, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    status, body = call("/")
    assert status == 200 and b"Sentinya Edge" in body
    assert call("/api/state")[0] == 200
    assert call("/", headers={"Host": "attaquant.example"})[0] == 403
    assert call("/api/config", "POST", {"Content-Type": "application/json"}, b"{}")[0] == 403
    assert call("/api/config", "POST", {"X-Sentinya-Edge": "1", "Origin": "https://attaquant.example",
                                        "Content-Type": "application/json"}, b"{}")[0] == 403
    ok = call("/api/config", "POST", {"X-Sentinya-Edge": "1", "Content-Type": "application/json"},
              json.dumps({"api": "http://serveur"}).encode())
    assert ok[0] == 200
    httpd.shutdown()
    app.close()
