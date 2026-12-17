"""Servidor HTTP (ServerSocket, hilo por conexión): API, estáticos, errores y concurrencia."""

import json
import os
from pathlib import Path
import shutil
import signal
import socket
import struct
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SERVER_SRC = ROOT / "src" / "com" / "hpc" / "lsdfms" / "server"


@unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "Requiere JDK 17+")
class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.classes = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.classes.cleanup)
        sources = list((ROOT / "src").rglob("*.java"))
        sources += list((ROOT / "tests" / "java" / "com").rglob("*.java"))
        subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-Xlint:all",
                        "-Werror", "-d", cls.classes.name, *map(str, sources)],
                       check=True, capture_output=True, text=True)

    # ------------------------------------------------------------ utilidades

    def start_server(self, admin_token=None, laboratory=False):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        data = Path(temp.name) / "data"
        data.mkdir()
        self.dataset = data
        subprocess.run(["python3", str(ROOT / "scripts" / "generate_cdr.py"), "--output", str(data),
                        "--files", "2", "--records-per-file", "100", "--seed", "7"],
                       check=True, capture_output=True, text=True)
        env = dict(os.environ)
        env.pop("LSDFMS_ADMIN_TOKEN", None)
        env.pop("LSDFMS_LAB_ENABLED", None)
        if admin_token is not None:
            env["LSDFMS_ADMIN_TOKEN"] = admin_token
        if laboratory:
            env["LSDFMS_LAB_ENABLED"] = "true"
        proc = subprocess.Popen(
            ["java", "-cp", self.classes.name, "com.hpc.lsdfms.Main", "serve", str(data),
             "--port", "0", "--web", str(ROOT / "web"), "--debounce-ms", "600000"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
            # Un padre en segundo plano puede heredar SIGINT ignorado; se restablece para el hook.
            preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
        self.addCleanup(self.stop, proc)
        found = {}
        ready = threading.Event()

        def pump():
            for line in proc.stdout:
                if line.startswith("SERVIDOR\t"):
                    found["address"] = line.strip().split("\t")[1]
                    ready.set()
        threading.Thread(target=pump, daemon=True).start()
        self.assertTrue(ready.wait(60), "El servidor no imprimió SERVIDOR")
        host, port = found["address"].rsplit(":", 1)
        self.assertEqual(host, "127.0.0.1")
        self.port = int(port)
        self.base = f"http://127.0.0.1:{self.port}"
        return proc

    @staticmethod
    def stop(proc):
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    def call(self, method, path, body=None, raw=None, headers=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        request = urllib.request.Request(self.base + path, data=data, method=method,
                                         headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.headers, error.read()

    def api(self, method, path, body=None, raw=None, expect=200):
        status, headers, payload = self.call(method, path, body, raw)
        self.assertEqual(status, expect, payload)
        self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(headers["Connection"], "close")
        return json.loads(payload.decode("utf-8"))

    def error(self, method, path, expect, body=None, raw=None):
        result = self.api(method, path, body, raw, expect)
        self.assertEqual(list(result), ["error"])
        self.assertIsInstance(result["error"], str)
        return result["error"]

    @staticmethod
    def record(phone, **extra):
        body = {"phone": phone, "timestamp": 1700000000123, "service": "VOZ", "cell": 12345,
                "duration": 60, "roaming": "PE"}
        body.update(extra)
        return body

    def find(self, phone):
        return self.api("GET", f"/api/search?col=phone&lo={phone}&hi={phone}")["results"]

    def wait_fresh(self):
        deadline = time.time() + 60
        while time.time() < deadline:
            status = self.api("GET", "/api/status")
            if not status["stale"] and not status["maintenanceRunning"]:
                return status
            time.sleep(0.1)
        self.fail("El mantenimiento no terminó")

    # ------------------------------------------------------------ pruebas

    def test_unit_json_and_parser(self):
        result = subprocess.run(["java", "-cp", self.classes.name,
                                 "com.hpc.lsdfms.server.ServerUnitTest"],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_server_code_avoids_forbidden_apis(self):
        for path in SERVER_SRC.glob("*.java"):
            text = path.read_text()
            self.assertNotIn("com.sun.net.httpserver", text, path.name)
            self.assertNotIn("Executor", text, path.name)
            self.assertNotIn("java.util.concurrent", text, path.name)

    def test_status_shape(self):
        self.start_server()
        status = self.api("GET", "/api/status")
        self.assertEqual(set(status), {"dataVersion", "indexVersion", "stale", "files", "totalRecords",
                                       "activeRecords", "deletedRecords", "queueDepth",
                                       "maintenanceRunning", "needsRecover", "lastMaintenance"})
        self.assertEqual(status["files"], 2)
        self.assertEqual(status["totalRecords"], 200)
        self.assertEqual(status["activeRecords"] + status["deletedRecords"], 200)
        self.assertFalse(status["stale"])
        self.assertFalse(status["needsRecover"])
        self.assertEqual(status["queueDepth"], 0)
        self.assertIsNone(status["lastMaintenance"])

    def test_insert_search_maintenance_flow(self):
        self.start_server()
        before = self.api("GET", "/api/status")
        phone = 59900000001
        created = self.api("POST", "/api/records", self.record(phone), expect=201)
        record = created["record"]
        self.assertEqual(set(record), {"fileId", "offset", "phone", "timestamp", "payloadLen", "service",
                                       "cell", "duration", "roaming", "source", "referenceVersion"})
        self.assertEqual((record["phone"], record["source"], record["service"], record["cell"]),
                         (phone, "delta", "VOZ", 12345))
        self.assertEqual(record["timestamp"], 1700000000123)
        self.assertEqual(created["dataVersion"], before["dataVersion"] + 1)
        status = self.api("GET", "/api/status")
        self.assertTrue(status["stale"])
        self.assertEqual(status["totalRecords"], before["totalRecords"] + 1)
        found = self.api("GET", f"/api/search?col=phone&lo={phone}&hi={phone}")
        self.assertEqual([r["source"] for r in found["results"]], ["delta"])
        self.assertFalse(found["truncated"])
        by_time = "/api/search?col=timestamp&lo=1700000000123&hi=1700000000123"
        self.assertEqual(self.api("GET", by_time)["results"], [record])
        by_size = self.api("GET", f"/api/search?col=size&lo={record['payloadLen']}&hi={record['payloadLen']}")
        self.assertIn(phone, [r["phone"] for r in by_size["results"]])

        self.assertEqual(self.api("POST", "/api/maintenance", expect=202), {"scheduled": True})
        fresh = self.wait_fresh()
        self.assertEqual(fresh["indexVersion"], fresh["dataVersion"])
        self.assertEqual(fresh["totalRecords"], fresh["activeRecords"])
        self.assertEqual(fresh["deletedRecords"], 0)
        self.assertEqual(fresh["files"], 1)  # PACK merges every partition into F_1.dat.
        last = fresh["lastMaintenance"]
        self.assertEqual(last["indexes"], ["phone", "timestamp", "size"])
        self.assertGreater(last["removedRecords"], 0)
        found = self.api("GET", f"/api/search?col=phone&lo={phone}&hi={phone}")
        self.assertEqual([r["source"] for r in found["results"]], ["index"])
        self.assertEqual(found["indexVersion"], fresh["indexVersion"])
        self.assertEqual(self.api("GET", by_time)["results"], found["results"])

    def test_timestamp_search_matches_generated_record(self):
        self.start_server()
        header = struct.Struct(">Biqq")
        with (self.dataset / "F_1.dat").open("rb") as source:
            while raw := source.read(header.size):
                offset = source.tell() - header.size
                deleted, length, phone, timestamp = header.unpack(raw)
                if not deleted:
                    break
                source.seek(length, 1)
            else:
                self.fail("El archivo generado no contiene registros activos")

        path = f"/api/search?col=timestamp&lo={timestamp}&hi={timestamp}"
        matches = self.api("GET", path)["results"]
        self.assertIn((1, offset, phone, timestamp),
                      [(r["fileId"], r["offset"], r["phone"], r["timestamp"]) for r in matches])

    def test_update_and_delete_flow(self):
        self.start_server()
        phone = 59900000010
        record = self.api("POST", "/api/records", self.record(phone), expect=201)["record"]
        updated = self.api("PUT", "/api/records", self.record(
            phone + 1, fileId=record["fileId"], offset=record["offset"], service="SMS",
            referenceVersion=record["referenceVersion"]))
        self.assertEqual(updated["old"], {"fileId": record["fileId"], "offset": record["offset"]})
        self.assertEqual((updated["record"]["phone"], updated["record"]["service"]), (phone + 1, "SMS"))
        self.assertEqual(self.find(phone), [])
        self.assertEqual(len(self.find(phone + 1)), 1)
        new = updated["record"]
        # La referencia anterior ya no es válida.
        self.error("PUT", "/api/records", 409, body=self.record(
            phone, fileId=record["fileId"], offset=record["offset"],
            referenceVersion=record["referenceVersion"]))
        path = (f"/api/records?fileId={new['fileId']}&offset={new['offset']}"
                f"&referenceVersion={new['referenceVersion']}")
        deleted = self.api("DELETE", path)
        self.assertTrue(deleted["deleted"])
        self.assertGreater(deleted["dataVersion"], updated["dataVersion"])
        self.assertEqual(self.find(phone + 1), [])
        self.error("DELETE", path, 409)
        self.error("DELETE", "/api/records?fileId=99&offset=0", 400)

    def test_stale_references_rejected_after_pack_and_restart(self):
        proc = self.start_server()
        old = self.api("GET", "/api/search?col=size&lo=0&hi=1000000")["results"][0]
        self.api("POST", "/api/maintenance", expect=202)
        self.wait_fresh()
        current = self.api("GET", "/api/search?col=size&lo=0&hi=1000000")["results"]
        fresh = next(r for r in current if r["fileId"] == 1 and r["offset"] == 0)
        self.assertNotEqual(old["referenceVersion"], fresh["referenceVersion"])
        before = self.api("GET", "/api/status")["dataVersion"]
        stale = {**fresh, "referenceVersion": old["referenceVersion"]}
        self.error("PUT", "/api/records", 409, body=stale)
        path = f"/api/records?fileId=1&offset=0&referenceVersion={old['referenceVersion']}"
        self.error("DELETE", path, 409)
        self.error("PUT", "/api/records", 400,
                   body={k: v for k, v in fresh.items() if k != "referenceVersion"})
        self.error("DELETE", "/api/records?fileId=1&offset=0", 400)
        self.assertEqual(self.api("GET", "/api/status")["dataVersion"], before)
        # PACK without writes still invalidates offsets (indexVersion need not change).
        self.api("POST", "/api/maintenance", expect=202)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            rows = self.find(fresh["phone"])
            if rows and rows[0]["referenceVersion"] != fresh["referenceVersion"]:
                break
            time.sleep(0.05)
        else:
            self.fail("PACK no invalidó las referencias")
        self.error("PUT", "/api/records", 409, body=fresh)
        inserted = self.api("POST", "/api/records", self.record(59900000999), expect=201)["record"]
        self.stop(proc)
        restarted = subprocess.Popen(
            ["java", "-cp", self.classes.name, "com.hpc.lsdfms.Main", "serve",
             str(self.dataset), "--port", str(self.port), "--web", str(ROOT / "web"),
             "--debounce-ms", "600000"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(self.stop, restarted)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                self.api("GET", "/api/status")
                break
            except OSError:
                time.sleep(0.05)
        else:
            self.fail("No arrancó el servidor")
        self.error("PUT", "/api/records", 409, body=rows[0])
        self.assertEqual(len(self.find(inserted["phone"])), 1,
                         "El delta persistido debe reindexarse al reiniciar")

    def test_validation_errors(self):
        self.start_server()
        good = self.record(59900000020)
        self.error("POST", "/api/records", 400, raw=b"{not json")
        self.error("POST", "/api/records", 400, raw=b"")
        self.error("POST", "/api/records", 400, raw=b"[1,2]")
        self.error("POST", "/api/records", 400, raw=b"\xff\xfe{}")
        self.error("POST", "/api/records", 400, raw=b'{"phone":1.5}')
        for key in good:
            body = dict(good)
            del body[key]
            self.error("POST", "/api/records", 400, body=body)
        for patch in ({"service": "FAX"}, {"cell": 5}, {"duration": 99999}, {"roaming": "XX"},
                      {"phone": "12"}, {"phone": 0}, {"timestamp": -1}, {"cell": "x"}, {"phone": None}):
            self.error("POST", "/api/records", 400, body={**good, **patch})
        self.error("PUT", "/api/records", 400, body=good)  # faltan fileId y offset
        self.error("PUT", "/api/records", 400, body={**good, "fileId": 1, "offset": -5})
        self.error("DELETE", "/api/records", 400)
        self.error("DELETE", "/api/records?fileId=a&offset=1", 400)
        self.error("GET", "/api/search", 400)
        self.error("GET", "/api/search?col=bogus&lo=1&hi=2", 400)
        self.error("GET", "/api/search?col=phone&lo=1", 400)
        self.error("GET", "/api/search?col=phone&lo=x&hi=2", 400)
        self.error("GET", "/api/search?col=phone&lo=5&hi=2", 400)
        for limit in ("0", "501", "-1", "abc"):
            self.error("GET", f"/api/search?col=phone&lo=1&hi=2&limit={limit}", 400)
        limited = self.api("GET", "/api/search?col=size&lo=0&hi=1000000")
        self.assertEqual((len(limited["results"]), limited["truncated"]), (100, True))
        everything = self.api("GET", "/api/search?col=size&lo=0&hi=1000000&limit=500")
        self.assertEqual((len(everything["results"]), everything["truncated"]),
                         (self.api("GET", "/api/status")["activeRecords"], False))
        self.assertEqual(self.api("GET", "/api/status")["dataVersion"], 0)

    def test_routing_and_protocol_limits(self):
        self.start_server()
        self.error("GET", "/api/nope", 404)
        self.error("GET", "/nope", 404)
        status, headers, _ = self.call("POST", "/api/status", raw=b"{}")
        self.assertEqual((status, headers["Allow"]), (405, "GET"))
        self.error("GET", "/api/maintenance", 405)
        self.error("PATCH", "/api/records", 405)
        self.error("POST", "/static/app.js", 405)
        self.error("POST", "/api/records", 413, raw=b"x" * (1024 * 1024 + 1))
        ok = self.call("POST", "/api/records", raw=b" " * (1024 * 1024 - 20) + b'{"phone":"x"}')
        self.assertEqual(ok[0], 400)  # límite exacto aceptado: falla por validación, no por tamaño
        status, _, payload = self.call("GET", "/api/status", headers={"X-Big": "a" * 20000})
        self.assertEqual(status, 431, payload)
        self.assertIn(b"HTTP/1.1 400", self.raw(b"GARBAGE\r\n\r\n"))
        self.assertIn(b"HTTP/1.1 400", self.raw(b"GET /api/status HTTP/1.1\r\nbad header\r\n\r\n"))
        self.assertIn(b"HTTP/1.1 400", self.raw(b"POST /api/records HTTP/1.1\r\nContent-Length: x\r\n\r\n"))
        self.assertIn(b"HTTP/1.1 200", self.raw(b"GET /api/status HTTP/1.0\r\n\r\n"))
        self.assertIn(b"HTTP/1.1 400", self.raw(b"GET /api/status HTTP/1.1\r\nHost: a"))  # cierre a medias

    def raw(self, data):
        with socket.create_connection(("127.0.0.1", self.port), timeout=20) as sock:
            sock.sendall(data)
            sock.shutdown(socket.SHUT_WR)
            chunks = []
            while chunk := sock.recv(65536):
                chunks.append(chunk)
        return b"".join(chunks)

    def test_static_files(self):
        self.start_server()
        for path, expected in (("/", "text/html"), ("/static/app.js", "text/javascript"),
                               ("/static/app.css", "text/css")):
            status, headers, body = self.call("GET", path)
            self.assertEqual(status, 200, path)
            self.assertTrue(headers["Content-Type"].startswith(expected), headers["Content-Type"])
            self.assertIn("utf-8", headers["Content-Type"])
            name = "index.html" if path == "/" else path.split("/")[-1]
            self.assertEqual(body, (ROOT / "web" / name).read_bytes())
        for path in ("/static/missing.js", "/static/", "/static/../Makefile", "/static/%2e%2e/Makefile",
                     "/static/..%2fMakefile", "/static/%2e%2e%2f%2e%2e%2fMakefile", "/static/.hidden",
                     "/static//etc/passwd", "/static/..\\Makefile"):
            self.assertEqual(self.call("GET", path)[0], 404, path)
        self.assertEqual(self.raw(b"GET /static/../Makefile HTTP/1.1\r\n\r\n")[:12], b"HTTP/1.1 404")

    def test_process_panel_readonly_without_configured_token(self):
        self.start_server()
        panel = self.api("GET", "/api/processes")
        self.assertFalse(panel["controlsEnabled"])
        self.assertFalse(panel["manual"])
        self.assertEqual(panel["operations"][0]["origin"], "startup")
        self.assertEqual(panel["operations"][0]["status"], "completed")
        self.error("POST", "/api/processes/index", 503, body={})
        self.error("POST", "/api/processes/mode", 503, body={"manual": True})
        self.error("POST", "/api/lab/runs", 503, body={})
        for path in ("/processes", "/static/processes.js", "/static/processes.css"):
            self.assertEqual(self.call("GET", path)[0], 200, path)

    def test_process_panel_controls_and_manual_index(self):
        self.start_server(admin_token="local-test-secret")
        self.error("POST", "/api/processes/index", 403, body={})
        self.assertTrue(self.api("GET", "/api/processes")["controlsEnabled"])
        headers = {"Authorization": "Bearer local-test-secret", "Content-Type": "application/json"}
        def control(path, body, expected):
            code, _, raw = self.call("POST", "/api/processes/" + path, body, headers=headers)
            self.assertEqual(code, expected, raw)
            return json.loads(raw)
        control("mode", {"manual": "yes"}, 400)
        control("mode", {"manual": True}, 200)
        self.assertTrue(self.api("GET", "/api/processes")["manual"])
        record = self.api("POST", "/api/records", self.record(59987654321), expect=201)["record"]
        before = self.api("GET", "/api/status")
        control("index", {}, 202)
        self.wait_fresh()
        after = self.api("GET", "/api/status")
        self.assertEqual(before["files"], after["files"])
        self.assertEqual(before["deletedRecords"], after["deletedRecords"])
        found = self.find(record["phone"])[0]
        self.assertEqual(record["referenceVersion"], found["referenceVersion"])
        self.assertEqual(record["offset"], found["offset"])
        operation = self.api("GET", "/api/processes")["operations"][0]
        self.assertEqual((operation["kind"], operation["status"]), ("INDEX", "completed"))
        self.assertIn("publish", [e["phase"] for e in operation["events"]])
        control("pack", {}, 202)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            panel = self.api("GET", "/api/processes")
            if panel["operations"][0]["kind"] == "PACK + INDEX" and not panel["busy"]:
                break
            time.sleep(0.05)
        else:
            self.fail("PACK no terminó")
        self.assertEqual(panel["operations"][0]["status"], "completed")
        self.assertNotEqual(record["referenceVersion"], self.find(record["phone"])[0]["referenceVersion"])
        control("mode", {"manual": False}, 200)
        self.assertFalse(self.api("GET", "/api/processes")["manual"])

    def lab_post(self, body, expected=202):
        code, _, raw = self.call("POST", "/api/lab/runs", body,
                                headers={"Authorization": "Bearer laboratory-test",
                                         "Content-Type": "application/json"})
        self.assertEqual(code, expected, raw)
        return json.loads(raw)

    def lab_wait(self):
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            panel = self.api("GET", "/api/lab/runs")
            if not panel["busy"]:
                return panel["history"][0]
            time.sleep(0.05)
        self.fail("El laboratorio no terminó")

    def test_laboratory_index_equivalence_and_isolation(self):
        self.start_server(admin_token="laboratory-test", laboratory=True)
        before = self.api("GET", "/api/status")
        original = {p.name: p.read_bytes() for p in self.dataset.iterdir() if p.suffix in (".dat", ".idx")}
        body = {"operation": "INDEX", "repetitions": 3, "workers": "1,2,4", "injectDeletes": False}
        self.error("POST", "/api/lab/runs", 403, body=body)
        self.lab_post({**body, "workers": "999"}, 400)
        self.lab_post({**body, "workers": "2,2"}, 400)
        self.lab_post({**body, "workers": ""}, 400)
        self.lab_post({**body, "repetitions": 4}, 400)
        self.lab_post({**body, "operation": "INVALID"}, 400)
        accepted = self.lab_post(body)
        self.lab_post(body, 409)
        result = self.lab_wait()
        self.assertEqual(result["id"], accepted["id"])
        self.assertEqual(result["status"], "completed", result)
        self.assertTrue(result["equivalent"])
        self.assertEqual(len(result["rows"]), 12)
        self.assertEqual(len(result["summary"]), 4)
        self.assertEqual(set(result["indexHashes"]), {"phone"})
        self.assertEqual(result["heapMiB"], 128)
        for summary in result["summary"]:
            rows = [r["elapsedUs"] for r in result["rows"]
                    if r["mode"] == summary["mode"] and r["workers"] == summary["workers"]]
            self.assertEqual(summary["medianUs"], sorted(rows)[1])
            self.assertEqual(summary["samples"], 3)
        self.assertTrue(all(r["validated"] for r in result["rows"]))
        self.lab_post(body, 409)  # Pausa posterior, no solo exclusión durante el trabajo.
        self.assertEqual(self.api("GET", "/api/status"), before)
        self.assertEqual(original, {p.name: p.read_bytes() for p in self.dataset.iterdir()
                                    if p.suffix in (".dat", ".idx")})
        self.assertEqual(self.call("GET", "/static/laboratory.js")[0], 200)

    def test_laboratory_pack_injected_deletes_and_isolation(self):
        self.start_server(admin_token="laboratory-test", laboratory=True)
        before = self.api("GET", "/api/status")
        original = {p.name: p.read_bytes() for p in self.dataset.iterdir() if p.suffix in (".dat", ".idx")}
        self.lab_post({"operation": "PACK", "repetitions": 1, "workers": "2,4", "injectDeletes": True})
        result = self.lab_wait()
        self.assertEqual(result["status"], "completed", result)
        self.assertGreater(result["injectedDeletes"], 0)
        self.assertGreater(result["reclaimedBytes"], 0)
        self.assertEqual(result["dataBytes"] - result["packedBytes"], result["reclaimedBytes"])
        self.assertTrue(result["equivalent"])
        self.assertEqual(len(result["rows"]), 3)
        self.assertEqual(set(result["indexHashes"]), {"phone", "timestamp", "size"})
        self.assertTrue(all(r["packUs"] > 0 and r["indexUs"] > 0 for r in result["rows"]))
        self.assertEqual(result["activeRecords"] + result["injectedDeletes"], before["activeRecords"])
        self.assertEqual(self.api("GET", "/api/status"), before)
        self.assertEqual(original, {p.name: p.read_bytes() for p in self.dataset.iterdir()
                                    if p.suffix in (".dat", ".idx")})

    def test_laboratory_disabled_fails_safely(self):
        self.start_server(admin_token="laboratory-test")
        self.assertFalse(self.api("GET", "/api/lab/runs")["enabled"])
        body = {"operation": "INDEX", "repetitions": 1, "workers": "2", "injectDeletes": False}
        self.lab_post(body, 503)

    def test_laboratory_oversize_reports_failed(self):
        self.start_server(admin_token="laboratory-test", laboratory=True)
        # Fixture propia: la admisión debe rechazar por tamaño antes de copiar o escanear.
        source = self.dataset / "F_1.dat"
        with source.open("r+b") as stream:
            stream.truncate(17 * 1024 * 1024)
        self.lab_post({"operation": "INDEX", "repetitions": 1, "workers": "2", "injectDeletes": False})
        result = self.lab_wait()
        self.assertEqual(result["status"], "failed")
        self.assertIn("16 MiB", result["error"])
        self.assertEqual(result["rows"], [])

    def test_concurrent_clients_keep_counts_consistent(self):
        self.start_server()
        initial = self.api("GET", "/api/status")
        clients, rounds = 16, 6
        errors, tally = [], {"inserts": 0, "deletes": 0}
        lock = threading.Lock()

        def client(n):
            try:
                inserts = deletes = 0
                for i in range(rounds):
                    phone = 59910000000 + n * 100 + i
                    rec = self.api("POST", "/api/records", self.record(phone), expect=201)["record"]
                    inserts += 1
                    found = self.find(phone)
                    assert [(r["fileId"], r["offset"]) for r in found] == [(rec["fileId"], rec["offset"])], found
                    self.api("GET", "/api/status")
                    if i % 2 == 0:
                        path = (f"/api/records?fileId={rec['fileId']}&offset={rec['offset']}"
                                f"&referenceVersion={rec['referenceVersion']}")
                        self.api("DELETE", path)
                        deletes += 1
                        assert self.find(phone) == []
                        if i == 0:
                            assert self.call("DELETE", path)[0] == 409
                with lock:
                    tally["inserts"] += inserts
                    tally["deletes"] += deletes
            except BaseException as exc:  # noqa: BLE001 - se informa en el hilo principal
                with lock:
                    errors.append(repr(exc))

        threads = [threading.Thread(target=client, args=(n,)) for n in range(clients)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(120)
        self.assertEqual(errors, [])
        self.assertEqual(tally, {"inserts": clients * rounds, "deletes": clients * rounds // 2})
        final = self.api("GET", "/api/status")
        self.assertEqual(final["totalRecords"], initial["totalRecords"] + tally["inserts"])
        self.assertEqual(final["deletedRecords"], initial["deletedRecords"] + tally["deletes"])
        self.assertEqual(final["activeRecords"],
                         initial["activeRecords"] + tally["inserts"] - tally["deletes"])
        self.assertEqual(final["dataVersion"], initial["dataVersion"] + tally["inserts"] + tally["deletes"])
        self.assertEqual(final["queueDepth"], 0)
        self.assertTrue(final["stale"])

    def test_shutdown_on_sigint(self):
        proc = self.start_server()
        self.api("GET", "/api/status")
        proc.send_signal(signal.SIGINT)
        proc.wait(20)
        self.assertIsNotNone(proc.returncode)
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", self.port), timeout=2).close()


if __name__ == "__main__":
    unittest.main()
