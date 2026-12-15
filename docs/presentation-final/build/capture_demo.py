"""Capture real console states while exercising the Java server."""

import json
import os
import struct
import subprocess
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from playwright.sync_api import expect, sync_playwright


BUILD = Path(__file__).resolve().parent
ROOT = BUILD.parents[2]
ASSETS = BUILD / "assets"
PHONE = "51912345678"
TIMESTAMP = 1795620600000
DEBOUNCE = 12000
LIMA = ZoneInfo("America/Lima")


def status(page):
    return page.request.get("/api/status").json()


def search(page):
    return page.request.get(f"/api/search?col=phone&lo={PHONE}&hi={PHONE}").json()


def local_date(timestamp):
    value = datetime.fromtimestamp(timestamp / 1000, LIMA).isoformat(timespec="milliseconds")[:23]
    clock, fraction = value.split(".")
    if fraction == "000":
        return clock.removesuffix(":00") if clock.endswith(":00") else clock
    return clock + "." + fraction.rstrip("0")


def search_by_time(page, timestamp):
    page.locator("#search-column").select_option("timestamp")
    page.locator("#search-lower").fill(local_date(timestamp))
    with page.expect_response(lambda response: "/api/search?" in response.url) as found:
        page.locator("#search-button").click()
    assert f"lo={timestamp}&hi={timestamp}" in found.value.url, found.value.url
    assert found.value.ok
    return found.value.json()["results"]


def first_active_record(dataset):
    header = struct.Struct(">Biqq")
    with (dataset / "F_1.dat").open("rb") as source:
        while raw := source.read(header.size):
            deleted, length, phone, timestamp = header.unpack(raw)
            if not deleted:
                return phone, timestamp
            source.seek(length, 1)
    raise AssertionError("Generated file contains no active records")


def capture(url, workspace, generated):
    with sync_playwright() as playwright:
        chrome = playwright.chromium.launch(
            channel="chrome",
            env={**os.environ, "TMPDIR": str(workspace)},
        )
        try:
            page = chrome.new_page(
                viewport={"width": 1440, "height": 980},
                device_scale_factor=1.5, timezone_id=LIMA.key, locale="es-PE", base_url=url,
            )
            page.goto(url)
            expect(page.locator("#save-record")).to_be_enabled(timeout=10000)
            assert not search(page)["results"]
            page.locator("#record-phone").fill(PHONE)
            page.locator("#record-timestamp").fill(local_date(TIMESTAMP))
            page.locator("#record-cell").fill("50642")
            with page.expect_response(lambda response: response.request.method == "POST"
                                      and response.url.endswith("/api/records")) as insertion:
                page.locator("#save-record").click()
            assert insertion.value.status == 201
            inserted_timestamp = insertion.value.json()["record"]["timestamp"]
            assert inserted_timestamp == TIMESTAMP, (inserted_timestamp, TIMESTAMP)
            assert [record["phone"] for record in search_by_time(page, TIMESTAMP)] == [int(PHONE)]
            row = page.locator("#result-rows tr")
            expect(row).to_contain_text("Delta")
            expect(page.locator("#index-badge")).to_contain_text("desactualizado", ignore_case=True)
            expect(page.locator("#search-button")).to_be_enabled()
            page.locator("#registros").screenshot(path=ASSETS / "consola-registros.png")
            page.locator("#estado").screenshot(path=ASSETS / "estado-desactualizado.png")
            before = {"status": status(page), "search": search(page)}
            assert before["status"]["stale"]
            assert before["search"]["results"][0]["source"] == "delta"

            expect(row).to_contain_text("Índice", timeout=25000)
            page.locator("#estado").screenshot(path=ASSETS / "estado-reindexado.png")
            after = {"status": status(page), "search": search(page)}
            assert not after["status"]["stale"]
            assert after["status"]["deletedRecords"] == 0
            assert after["status"]["dataVersion"] == after["status"]["indexVersion"]
            assert after["search"]["results"][0]["source"] == "index"
            assert after["search"]["results"][0]["offset"] != before["search"]["results"][0]["offset"]

            row.get_by_role("button", name="Editar registro", exact=False).click()
            edited_timestamp = TIMESTAMP + 123
            page.locator("#record-timestamp").fill(local_date(edited_timestamp))
            page.locator("#record-duration").fill("90")
            with page.expect_response(lambda response: response.request.method == "PUT") as update:
                page.locator("#save-record").click()
            assert update.value.json()["record"]["timestamp"] == edited_timestamp
            expect(page.locator("#result-summary")).to_have_text("No se encontraron registros.")
            assert [record["phone"] for record in search_by_time(page, edited_timestamp)] == [int(PHONE)]
            expect(row).to_contain_text("90 s")
            expect(row.get_by_role("button", name="Eliminar registro", exact=False)).to_be_enabled()
            row.get_by_role("button", name="Eliminar registro", exact=False).click()
            with page.expect_response(lambda response: response.request.method == "DELETE") as deletion:
                page.locator("#confirm-delete").click()
            expect(page.locator("#result-summary")).to_have_text("No se encontraron registros.")
            assert update.value.ok and deletion.value.ok
            assert not search(page)["results"]
            generated_phone, generated_timestamp = generated
            generated_hits = search_by_time(page, generated_timestamp)
            generated_hit, = [record for record in generated_hits if record["phone"] == generated_phone
                              and record["timestamp"] == generated_timestamp]
            generated_row = row.filter(has_text=str(generated_phone))
            expect(generated_row).to_contain_text("Índice")
            generated_row.get_by_role("button", name="Editar registro", exact=False).click()
            expect(page.locator("#record-timestamp")).to_have_value(local_date(generated_timestamp))
            page.locator("#record-duration").fill(str((generated_hit["duration"] + 1) % 3601))
            with page.expect_response(lambda response: response.request.method == "PUT") as generated_edit:
                page.locator("#save-record").click()
            assert generated_edit.value.ok
            assert generated_edit.value.json()["record"]["timestamp"] == generated_timestamp
            return {"antes": before, "después": after, "alta_http": insertion.value.status,
                    "edición_http": update.value.status, "baja_http": deletion.value.status,
                    "búsqueda_tras_baja": search(page),
                    "búsquedas_fecha_ms": {"alta": inserted_timestamp, "edición": edited_timestamp,
                                          "generado": generated_timestamp}}
        finally:
            chrome.close()


def main():
    ASSETS.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix=".capture-", dir=BUILD) as temporary:
        workspace = Path(temporary)
        classes = workspace / "classes"
        dataset = workspace / "demo"
        subprocess.run(["make", "build", f"CLASSES={classes}"], cwd=ROOT, check=True)
        subprocess.run(["python3", "scripts/generate_cdr.py", "--output", str(dataset),
                        "--files", "4", "--total-size", "2MiB", "--seed", "42"],
                       cwd=ROOT, check=True)
        generated = first_active_record(dataset)
        command = ["java", "-cp", str(classes), "com.hpc.lsdfms.Main", "serve", str(dataset),
                   "--port", "0", "--debounce-ms", str(DEBOUNCE)]
        server = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, text=True)
        try:
            banner = server.stdout.readline().strip()
            assert banner.startswith("SERVIDOR\t"), banner
            evidence = capture("http://" + banner.split("\t", 1)[1], workspace, generated)
            evidence["manifest"] = json.loads((dataset / "manifest.json").read_text())
            (ASSETS / "demo-evidencia.json").write_text(
                json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
            )
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()
