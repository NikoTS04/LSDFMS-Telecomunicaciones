"""Build the editable LSDFMS presentation and its title manifest."""

import json
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt


BUILD = Path(__file__).resolve().parent
OUT = BUILD.parent
ROOT = BUILD.parents[2]
ASSETS = BUILD / "assets"
W, H = 40 / 3, 7.5
C = dict(ink="102638", body="284456", mute="456276", dark="0F2639", deep="17374D",
         paper="F7FAFA", white="FFFFFF", rule="CADCE2", teal="00685B", mint="75E0C2",
         sea="DFF2EB", blue="1D5F8E", ice="E5F0F9", amber="8B491C", sand="F9EADC",
         light="CBDFE8")

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(W), Inches(H)
prs.core_properties.title = "LSDFMS · Telecomunicaciones"
prs.core_properties.subject = "Sustentación de Programación Concurrente y Paralela"
prs.core_properties.author = "Proyecto LSDFMS"
titles = []


def rgb(color):
    return RGBColor.from_string(C[color])


def rect(slide, x, y, w, h, color):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y),
                                   Inches(w), Inches(h))
    style = shape._element.find("{http://schemas.openxmlformats.org/presentationml/2006/main}style")
    if style is not None:
        shape._element.remove(style)
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(color)
    shape.line.fill.background()
    return shape


def txt(slide, value, x, y, w, h, size=18, color="ink", bold=False,
        face="Arial", align=PP_ALIGN.LEFT):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.TOP
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = Pt(0)
    for index, line in enumerate(value.split("\n")):
        p = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        p.space_before = p.space_after = Pt(0)
        p.line_spacing = 1.05
        p.alignment = align
        run = p.add_run()
        run.text = line
        run.font.name, run.font.size = face, Pt(size)
        run.font.bold, run.font.color.rgb = bold, rgb(color)
    return shape


def label(slide, value, x, y, w=10, color="teal", size=12):
    return txt(slide, value.upper(), x, y, w, .25, size, color, True)


def image(slide, filename, x, y, w, h, alt):
    path = ASSETS / filename
    with Image.open(path) as source:
        iw, ih = source.size
    scale = min(w / iw, h / ih)
    pw, ph = iw * scale, ih * scale
    picture = slide.shapes.add_picture(str(path), Inches(x + (w - pw) / 2),
                                       Inches(y + (h - ph) / 2), Inches(pw), Inches(ph))
    picture._element.nvPicPr.cNvPr.set("descr", alt)


def slide(title, section="", subtitle="", source="", dark=False):
    page = prs.slides.add_slide(prs.slide_layouts[6])
    titles.append(title)
    page.background.fill.solid()
    page.background.fill.fore_color.rgb = rgb("dark" if dark else "paper")
    if section:
        rect(page, .66, .50, .31, .075, "mint" if dark else "teal")
        label(page, section, 1.10, .43, color="mint" if dark else "teal")
        txt(page, title, .65, .84, 12.02, .76, 38, "white" if dark else "ink",
            True, "Arial Narrow")
        if subtitle:
            txt(page, subtitle, .68, 1.62, 11.95, .56, 17, "light" if dark else "body")
        rect(page, .67, 6.96, 12, .015, "mute" if dark else "rule")
        txt(page, "LSDFMS  /  " + source, .68, 7.08, 11.40, .20, 9,
            "light" if dark else "mute")
        txt(page, f"{len(titles):02}", 12.18, 7.06, .48, .26, 11,
            "light" if dark else "mute", True, align=PP_ALIGN.RIGHT)
    if source:
        page.notes_slide.notes_text_frame.text = "Fuentes de la diapositiva. " + source
    return page


def arrow(page, x, y, w=.37, color="teal"):
    txt(page, "→", x, y, w, .38, 20, color, True, align=PP_ALIGN.CENTER)


def node(page, title, detail, x, y, w, fill="sea", accent="teal", h=1.03):
    rect(page, x, y, w, h, fill)
    rect(page, x, y, .05, h, accent)
    txt(page, title, x + .18, y + .14, w - .33, .38, 21, bold=True, face="Arial Narrow")
    txt(page, detail, x + .18, y + .54, w - .33, h - .55, 13, "body")


def callout(page, text, y=6.22, fill="sea", color="teal"):
    rect(page, .68, y, 11.98, .49, fill)
    txt(page, text, .86, y + .105, 11.55, .27, 15, color, True)


def cover():
    title = "LSDFMS gestiona registros de telecomunicaciones en disco"
    p = slide(title, dark=True, source="README.md · git log --first-parent main")
    rect(p, 9.085, 0, 4.25, H, "deep")
    rect(p, 9.085, 0, .10, H, "mint")
    label(p, "PROGRAMACIÓN CONCURRENTE Y PARALELA", .78, .72, color="mint")
    txt(p, "LSDFMS", .75, 1.25, 5.8, .67, 32, "light", True)
    txt(p, "Gestiona registros de\ntelecomunicaciones\nen disco", .74, 2.06, 8.26, 3.00,
        58, "white", True, "Arial Narrow")
    rect(p, .78, 5.26, .65, .06, "mint")
    txt(p, "Sustentación del proyecto · sprints 1–6", .78, 5.60, 7.9, .52, 21, "light")
    for y, title, detail in [(1.83, "INDEX", "Ordenar referencias"),
                             (3.17, "PACK", "Recuperar espacio"),
                             (4.51, "Consola CDR", "Operar el motor")]:
        rect(p, 9.53, y + .13, .087, .087, "mint")
        txt(p, title, 9.82, y, 2.98, .44, 27, "white", True, "Arial Narrow")
        txt(p, detail, 9.83, y + .49, 3, .32, 16, "light")
        rect(p, 9.55, y + .99, 3.14, .012, "mute")


def format_cdr():
    p = slide("El motor accede a cada CDR por archivo y posición", "Problema y formato",
              "El conjunto sintético modela voz, SMS y datos en archivos binarios de longitud variable.",
              "scripts/generate_cdr.py · CdrFormat.java · IndexEntry.java · ColumnSearch.java")
    label(p, "Registro CDR en disco", .70, 2.47)
    x = .70
    for w, title, desc, fill in [(1.68, "Marca", "Borrado lógico", "sand"),
                                 (2.12, "Longitud", "Tamaño del contenido", "ice"),
                                 (2.08, "Teléfono", "Clave del abonado", "sea"),
                                 (2.25, "Fecha y hora", "Marca temporal", "ice"),
                                 (3.85, "Contenido variable", "Servicio, celda, duración y roaming", "sea")]:
        node(p, title, desc, x, 2.83, w - .09, fill, "teal" if fill == "sea" else "blue")
        x += w
    txt(p, "Cabecera fija de 21 bytes", .70, 4.00, 6.50, .38, 19, "body", True)
    label(p, "Entrada de índice · 20 bytes", .70, 4.80)
    node(p, "Clave + archivo + posición", "Búsqueda binaria en el índice", .70, 5.15, 5.28)
    arrow(p, 6.10, 5.43, .65)
    node(p, "Lectura directa en F_<id>.dat", "Se verifica la referencia y se omiten los borrados", 6.91,
         5.15, 5.75, "ice", "blue")


def architecture():
    p = slide("La consola y la línea de comandos comparten el motor", "Arquitectura",
              "La aplicación web usa el servicio del dataset. La CLI también ejecuta el motor directamente.",
              "Main.java · ServeCommand.java · ApiRoutes.java · DatasetService.java · DatasetAccess.java")
    for x, heading, body, fill in [( .69, "Consola web", "HTML, CSS y JavaScript", "sea"),
                                   ( 3.78, "Servidor HTTP", "Socket, rutas y JSON", "ice"),
                                   ( 6.87, "DatasetService", "Coordina lecturas y cambios", "sea"),
                                   ( 9.96, "Motor Java", "INDEX, búsqueda y PACK", "ice")]:
        node(p, heading, body, x, 2.55, 2.69, fill)
        if x < 9:
            arrow(p, x + 2.70, 2.83)
    node(p, "CLI", "Operaciones directas sobre el dataset", 6.87, 4.07, 2.69, "sand", "amber", 1.24)
    txt(p, "↗", 9.54, 3.76, .43, .38, 20, "teal", True, align=PP_ALIGN.CENTER)
    node(p, "Archivos locales", "CDR, índices y temporales de mantenimiento", 9.96, 4.07,
         2.69, "ice", "blue", 1.24)
    txt(p, "↓", 11.05, 3.60, .45, .35, 19, "teal", True, align=PP_ALIGN.CENTER)
    callout(p, "El acceso cooperativo por dataset protege las operaciones sobre disco.")


def engines():
    p = slide("Ambos motores generan el mismo índice de teléfono", "Evolución de los motores",
              "El motor secuencial sirve de referencia para verificar la ruta paralela.",
              "SequentialEngine.java · ParallelEngine.java · git log --first-parent main · benchmark_index.py")
    node(p, "Secuencial", "index", .68, 2.43, 2.38, "ice", "blue")
    node(p, "Paralelo", "index-parallel", .68, 3.70, 2.38)
    for y, copy, desc, color in [(2.43, "Escanea y ordena en secuencia",
                                  "Una ruta de trabajo", "ice"),
                                 (3.70, "Reparte rangos y combina tuplas",
                                  "Trabajadores limitados por los rangos de registros", "sea")]:
        arrow(p, 3.12, y + .28)
        node(p, copy, desc, 3.52, y, 5.25, color)
        arrow(p, 8.87, y + .28)
    rect(p, 9.30, 2.43, 3.36, 2.30, "dark")
    txt(p, "index_phone.idx", 9.51, 3.05, 2.93, .40, 22, "white", True, "Arial Narrow")
    txt(p, "Clave, archivo y posición\nSecuencia de bytes verificada", 9.52, 3.58, 2.92, .73, 14, "light")
    label(p, "Historial en main", .69, 5.23)
    for i, caption in enumerate(["INDEX y búsqueda", "PACK y recuperación", "INDEX paralelo",
                                 "PACK paralelo", "Ordenación externa", "Servidor y consola"], 1):
        x = .69 + (i - 1) * 2.00
        rect(p, x, 5.64, 1.86, .035, "teal")
        label(p, f"Sprint {i}", x, 5.77, 1.84, size=10)
        txt(p, caption, x, 6.06, 1.84, .48, 14, "body", True)


def external_sort():
    p = slide("La ordenación externa permite superar el heap", "Escala en disco",
              "El motor ordena bloques de tuplas y fusiona grupos acotados de archivos temporales.",
              "ExternalIndex.java · docs/benchmarks/sprint5-large-index/{metadata,summary}.json")
    for i, (head, sub) in enumerate([("Leer bloques", "Presupuesto de tuplas"),
                                     ("Ordenar y guardar", "Tramos ordenados en disco"),
                                     ("Fusionar por grupos", "Entradas y búferes acotados"),
                                     ("Publicar índice", "Verificación del conteo final")]):
        x = .69 + i * 3.08
        node(p, head, sub, x, 2.37, 2.70, "ice" if i % 2 == 0 else "sea")
        if i < 3:
            arrow(p, x + 2.70, 2.64)
    rect(p, .69, 3.79, 11.97, 2.21, "dark")
    for i, (number, caption) in enumerate([("4 GiB", "Conjunto sintético"),
                                           ("771 MiB", "Índice de teléfono"),
                                           ("512 MiB", "Heap máximo de la JVM")]):
        x = .94 + i * 3.95
        txt(p, number, x, 4.12, 3.55, .78, 45, "mint", True, "Arial Narrow")
        txt(p, caption, x, 5.08, 3.55, .41, 18, "white")
    txt(p, "Una ejecución por motor validó orden, conteo y el mismo SHA-256.", .70, 6.26,
        11.88, .38, 16, "body")


def columns():
    p = slide("Cada columna se indexa en su propio hilo", "Paralelismo de tareas",
              "Cada tarea extrae y ordena una clave distinta sobre los mismos archivos CDR.",
              "ColumnIndexBuilder.java · ColumnIndex.java · ColumnSearch.java · tests/test_column_index.py")
    label(p, "Tarea", .98, 2.35, 2.10)
    label(p, "Hilo Java explícito", 4.25, 2.35, 3.70)
    label(p, "Índice publicado", 8.78, 2.35, 3.36)
    for i, (name, col) in enumerate([("Teléfono", "phone"), ("Fecha y hora", "timestamp"),
                                      ("Tamaño del contenido", "size")]):
        y = 2.75 + i * .88
        rect(p, .70, y, 11.95, .72, "sea" if i % 2 == 0 else "ice")
        txt(p, name, .98, y + .19, 3, .40, 20, bold=True, face="Arial Narrow")
        txt(p, f"lsdfms-index-{col}", 4.25, y + .22, 4.00, .34, 15, "body", face="Liberation Mono")
        txt(p, f"index_{col}.idx", 8.78, y + .22, 3.68, .34, 15, "body", face="Liberation Mono")
    txt(p, "La publicación espera a los tres hilos. La ordenación externa reparte el presupuesto.",
        .71, 5.69, 11.80, .43, 17, "body")
    callout(p, "La búsqueda exacta o por rango usa el índice de la columna solicitada.")


def pack():
    p = slide("PACK compacta por rangos y deja un único F_1.dat", "Paralelismo de datos",
              "Cada tarea copia los registros activos de un rango alineado a cabeceras y conserva su orden.",
              "ParallelEngine.java · PackMaintenance.java · RecordRanges.java · FileCompactor.java · DatasetService.java")
    for x, heading in [(.87, "Rango de registros"), (4.05, "Parcial limpio"),
                       (8.58, "Unión en F_1.dat")]:
        label(p, heading, x, 2.36, 3.7)
    for i, (filename, fill) in enumerate([("rango 1", "sea"), ("rango 2", "ice"), ("rango n", "sea")]):
        y = 2.76 + i * .73
        rect(p, .69, y, 11.96, .60, fill)
        txt(p, filename, .88, y + .16, 2.03, .34, 15, "ink", face="Liberation Mono")
        arrow(p, 3.32, y + .095)
        txt(p, "Copiar activos y validar", 4.06, y + .15, 4.09, .34, 17, "body")
        arrow(p, 7.78, y + .095)
        txt(p, "parcial " + filename[6:] + " en orden", 8.58, y + .15, 3.82, .34, 17, "ink", True)
    callout(p, "Los parciales se unen en un único F_1.dat y después se reconstruyen los tres índices.", 5.19)
    txt(p, "Un marcador con fase COMMIT permite recuperar tras un corte. El mantenimiento web compacta en modo secuencial.",
        .70, 5.95, 11.88, .49, 16, "body")


def queue():
    p = slide("La cola sincronizada ordena las mutaciones", "Concurrencia del servicio",
              "Varios clientes producen solicitudes. Un único hilo aplica las escrituras.",
              "SyncQueue.java · ResultSlot.java · DatasetService.java · ReadWriteGuard.java · MaintenanceWorker.java")
    node(p, "Clientes HTTP", "Alta, edición o baja", .69, 2.40, 3.05, "ice", "blue")
    arrow(p, 3.85, 2.68)
    node(p, "Cola FIFO acotada", "synchronized · wait · notifyAll", 4.32, 2.40, 4.03)
    arrow(p, 8.45, 2.68)
    node(p, "Hilo aplicador", "Una escritura a la vez", 8.93, 2.40, 3.73, "ice", "blue")
    rect(p, .70, 3.75, 11.96, .45, "sand")
    txt(p, "←  ResultSlot devuelve el resultado o el error al cliente de cada solicitud.",
        .90, 3.83, 11.55, .30, 16, "amber", True)
    node(p, "Búsqueda", "Consulta el índice y el delta de altas", .69, 4.64, 5.75, "ice", "blue")
    node(p, "Mantenimiento en segundo plano", "PACK y reindexación con acceso exclusivo",
         6.77, 4.64, 5.89)
    callout(p, "El servicio agrupa cambios antes de lanzar el mantenimiento.")


def console():
    p = slide("La consola permite buscar, insertar, editar y eliminar", "Aplicación web",
              "La consola usa una API JSON servida con ServerSocket y un hilo por conexión.",
              "Captura local con build/capture_demo.py · HttpServer.java · ApiRoutes.java · web/")
    rect(p, .68, 2.53, 8.85, 3.20, "rule")
    rect(p, .70, 2.55, 8.81, 3.16, "white")
    image(p, "consola-registros.png", .73, 2.57, 8.75, 3.12,
          "Consola conectada al servidor Java con formularios de búsqueda y alta y un resultado de origen Delta")
    txt(p, "La búsqueda por fecha/hora conserva los milisegundos.", .70, 6.05,
        8.75, .41, 15, "body")
    for y, heading, desc in [(2.64, "Consultar", "GET /api/search"),
                              (3.56, "Modificar", "POST, PUT o DELETE\n/api/records"),
                              (4.77, "Supervisar", "GET /api/status"),
                              (5.69, "Solicitar PACK", "POST /api/maintenance")]:
        txt(p, heading, 9.77, y, 2.88, .39, 22, "teal", True, "Arial Narrow")
        txt(p, desc, 9.78, y + .43, 2.87, .61, 12, "body", face="Liberation Mono")


def before_after():
    p = slide("El mantenimiento vuelve a alinear datos e índices", "Demostración en vivo",
              "La misma búsqueda encuentra el alta primero en el delta y luego en el índice reconstruido.",
              "Capturas con build/capture_demo.py · build/assets/demo-evidencia.json")
    evidence = json.loads((ASSETS / "demo-evidencia.json").read_text())
    for x, phase, filename, header, caption, fill, accent in [
            (.69, "antes", "estado-desactualizado.png", "Después del alta",
             "La búsqueda encuentra el registro en el delta.", "sand", "amber"),
            (6.77, "después", "estado-reindexado.png", "Después de PACK y reindexación",
             "La búsqueda lo encuentra en el índice.", "sea", "teal")]:
        status = evidence[phase]["status"]
        label(p, header, x, 2.48, 5.87, accent)
        rect(p, x, 2.89, 5.88, 1.99, "rule")
        rect(p, x + .02, 2.91, 5.84, 1.95, "white")
        image(p, filename, x + .04, 2.94, 5.80, 1.88, header + " en el servidor local")
        rect(p, x, 5.08, 5.88, 1.16, fill)
        txt(p, f'Datos {status["dataVersion"]}  /  Índice {status["indexVersion"]}',
            x + .18, 5.24, 5.5, .39, 22, accent, True, "Arial Narrow")
        txt(p, caption, x + .19, 5.72, 5.48, .40, 15, "body")
    txt(p, "La consola actualiza los resultados cuando cambia la versión del índice.", .70, 6.47,
        11.89, .30, 14, "body")


def number(value, precision):
    return f"{value:.{precision}f}".replace(".", ",")


def index_results():
    data = json.loads((ROOT / "docs/benchmarks/sprint5-index-2GiB/summary.json").read_text())
    results = data["results"]
    best = min(results, key=lambda result: result["median_seconds"])
    baseline = results[0]["median_seconds"]
    workers = best["requested_workers"]
    p = slide(f"INDEX bajó de {number(baseline, 2)} a {number(best['median_seconds'], 2)} s con {workers} trabajadores",
              "Medición histórica · sprint 5",
              "Índice de teléfono · conjunto de 2 GiB · heap máximo de 512 MiB · 5 mediciones por configuración.",
              "docs/benchmarks/sprint5-index-2GiB/{summary,metadata}.json · scripts/benchmark_index.py")
    label(p, "Mediana de tiempo total (s)", 3.00, 2.31)
    for i, result in enumerate(results):
        y = 2.73 + i * .56
        kind = "Secuencial" if i == 0 else "Paralelo · " + str(result["requested_workers"])
        txt(p, kind, .70, y + .04, 2.25, .33, 16, "body", i == 0 or result is best)
        value = result["median_seconds"]
        w = 6.73 * value / baseline
        rect(p, 3.00, y, w, .37, "teal" if result is best else "blue")
        txt(p, number(value, 2), 3.00 + w + .14, y + .025, .82, .32, 15, "ink", True)
    rect(p, 10.48, 3.43, 2.18, 2.36, "sea")
    txt(p, number(best["speedup"], 2) + "×", 10.65, 3.66, 1.86, .58, 31, "teal", True, "Arial Narrow")
    txt(p, "Aceleración frente\nal secuencial", 10.66, 4.37, 1.83, .77, 14, "body")
    txt(p, "Ambos motores produjeron el mismo SHA-256. La caché del sistema operativo no se controló.",
        .70, 6.43, 11.80, .34, 14, "body")


def pack_results():
    series = [json.loads((ASSETS / f"benchmark-pack-1gib-merged/w{workers}/summary.json").read_text())
              for workers in (1, 2, 4, 8)]
    best = max((trial["results"][1] for trial in series), key=lambda row: row["speedup"])
    if best["speedup"] > 1:
        title = f"PACK aceleró {number(best['speedup'], 2)}× con {best['workers']} trabajadores"
    else:
        title = "PACK secuencial fue más rápido en las cuatro series"
    p = slide(title, "Medición local de PACK y reindexación",
              "1 GiB · 16 archivos de entrada · heap de 512 MiB · 5 mediciones por motor y serie.",
              "build/assets/benchmark-pack-1gib-merged/w{1,2,4,8}/ · scripts/benchmark_pack.py")
    for x, name, width in [(.91, "Trabajadores", 1.78), (2.85, "Secuencial (s)", 1.83),
                           (4.82, "Paralelo (s)", 1.68), (6.61, "Aceleración", 1.60)]:
        label(p, name, x, 2.39, width, size=11)
    for i, trial in enumerate(series):
        y = 2.78 + i * .63
        seq, par = trial["results"]
        highlight = best["workers"] == par["workers"]
        rect(p, .70, y, 7.66, .53, "sea" if highlight else "ice")
        for x, value in [
            (.91, str(par["workers"])),
            (2.85, number(seq["median_seconds"], 2)),
            (4.82, number(par["median_seconds"], 2)),
            (6.61, number(par["speedup"], 2) + "×"),
        ]:
            txt(p, value, x, y + .13, 1.52, .31, 16, "ink", highlight)
    rect(p, 8.63, 2.78, 4.03, 2.42, "dark")
    txt(p, number(series[0]["reclaimed"] / 2**20, 2) + " MiB", 8.86, 3.04, 3.58, .70,
        34, "mint", True, "Arial Narrow")
    txt(p, "Recuperados en cada ejecución", 8.86, 3.89, 3.50, .62, 17, "white")
    txt(p, "F_1.dat único e índice de\nteléfono verificados", 8.87, 4.54, 3.48, .52, 13, "light")
    txt(p, "Medianas de tiempo total, incluida la reindexación. El secuencial se volvió a medir en cada serie.",
        .72, 5.58, 11.90, .42, 15, "body")
    callout(p, "La caché quedó sin controlar y la prueba no separa tiempos de CPU y disco.")


def requirement(title, requested, implementation, evidence, source, pending=None, met=False):
    p = slide(title, "Requisito del profesor", source=source)
    for i, (heading, body) in enumerate([
        ("Pedido", requested), ("Implementación", implementation), ("Evidencia", evidence)
    ]):
        y = 2.13 + i * 1.13
        rect(p, .70, y, 11.96, .92, "ice" if i != 1 else "sea")
        label(p, heading, .94, y + .22, 2.03)
        txt(p, body, 3.00, y + .19, 9.31, .64, 17, "body")
    if pending:
        callout(p, pending, 5.83, *(("sea", "teal") if met else ("sand", "amber")))


def requirement_storage():
    requirement("Los índices dan acceso directo a CDR en disco",
                "Usar archivos binarios de gran tamaño, con registros de longitud variable y acceso directo.",
                "CdrFormat y ColumnSearch ubican registros por archivo y posición. ExternalIndex ordena por bloques.",
                "Prueba de interoperabilidad Python–Java y prueba histórica de un índice de 771 MiB con heap de 512 MiB.",
                "Reunión 10:59–16:51 y 34:43–36:08 · tests/test_java_interop.py · benchmark sprint5-large-index",
                "La prueba histórica rebasa el heap. Sigue pendiente superar la RAM física.")


def requirement_columns():
    requirement("Un hilo por columna ejecuta tareas independientes",
                "Asignar un hilo a cada índice porque la generación por columna es independiente.",
                "ColumnIndexBuilder inicia un Thread para teléfono, otro para fecha/hora y otro para tamaño.",
                "La prueba de columnas compara las tres salidas con un oráculo y cubre la coordinación ante fallos.",
                "Audio 00:00–00:30 · ColumnIndexBuilder.java · tests/test_column_index.py · ColumnIndexTest.java")


def requirement_pack():
    requirement("PACK compacta por rangos y deja un único archivo",
                "Particionar los datos, eliminar los marcados y unir las salidas limpias en un archivo.",
                "ParallelEngine y PackMaintenance compactan rangos en parciales, los unen en un F_1.dat y reconstruyen los índices.",
                "Pruebas de fallo antes y después del COMMIT, RangeIndexTest y un único F_1.dat verificado en el benchmark de 1 GiB.",
                "Audio 00:31–01:06 · PackMaintenance.java · RecordRanges.java · tests/test_pack.py · PackFaultTest.java",
                "Requisito cumplido. El resultado es un único F_1.dat con los activos en orden.", met=True)


def requirement_queue():
    requirement("La cola coordina solicitudes y sus respuestas",
                "Sincronizar las peticiones de varios clientes y devolver a cada uno su respuesta.",
                "SyncQueue usa un monitor propio. DatasetService aplica las mutaciones en orden y responde por ResultSlot.",
                "Las pruebas de cola y servidor verifican productores concurrentes y conteos finales consistentes.",
                "Audio 01:39–01:48 · Reunión 43:56–45:37 · tests/test_mutations.py · tests/test_server.py")


def requirement_web():
    requirement("La consola refleja cambios tras reindexar",
                "Ofrecer altas, bajas, cambios y búsquedas. Compactar y reindexar para reflejar las mutaciones.",
                "ApiRoutes expone las operaciones. MaintenanceWorker y DatasetService mantienen los índices en segundo plano.",
                "La consola local mostró el paso de Delta a Índice y encontró registros nuevos y generados por fecha exacta.",
                "Audio 01:48–02:38 · ApiRoutes.java · DatasetService.java · capturas 9–10",
                "Flujo demostrado en servidor local. El despliegue en nube queda pendiente.")


def requirement_dependencies():
    requirement("El proyecto implementa sus componentes clave",
                "Trabajar sin frameworks ni bibliotecas que resuelvan el ejercicio.",
                "HttpServer usa ServerSocket. SyncQueue y los hilos por columna son propios. La web usa HTML, CSS y JavaScript.",
                "El Makefile compila con javac. Las pruebas comprueban que el servidor y la cola evitan las API prohibidas.",
                "Audio 01:15–01:28 · Reunión 54:46–55:36 · Makefile · tests/test_server.py · tests/test_mutations.py",
                "La CLI usa Executors del JDK. Una restricción que excluya esas utilidades se cumple en parte.")


def lessons():
    p = slide("Los sprints dejaron tres lecciones de ingeniería", "Lecciones aprendidas",
              source="git log --first-parent main · odd/tasks/server-queue-indexes.md · build/evidencia.md")
    for i, (phase, title, body) in enumerate([
        ("Sprints 1 y 2", "Una referencia vale mientras conserva su posición",
         "PACK mueve registros. Tras compactar, hay que reconstruir los índices y prever la recuperación."),
        ("Sprints 3, 4 y 5", "El rendimiento y la memoria se prueban por separado",
         "La ordenación externa permite generar un índice mayor que el heap. El beneficio de PACK se mide por configuración."),
        ("Sprint 6 y seguimiento", "Las unidades forman parte del contrato",
         "La búsqueda exacta requiere milisegundos desde el archivo y la API hasta el formulario web."),
    ]):
        y = 2.17 + i * 1.37
        rect(p, .70, y, 11.96, 1.19, "sea" if i % 2 else "ice")
        label(p, phase, .91, y + .23, 2.48, size=11)
        txt(p, title, 3.55, y + .18, 8.81, .41, 22, bold=True, face="Arial Narrow")
        txt(p, body, 3.56, y + .63, 8.70, .52, 15, "body")


def close():
    p = slide("El ciclo completo funciona en un servidor local", "Conclusiones", "",
              "build/evidencia.md · docs/benchmarks/ · git log --first-parent main", dark=True)
    for x, heading, items in [
            (.70, "Demostrado", [
                "Acceso directo y un índice de teléfono mayor que el heap.",
                "Paralelismo por columnas y por rangos.",
                "Consola con CRUD, búsqueda por fecha y mantenimiento automático.",
                "PACK deja un único F_1.dat y se recupera."
            ]),
            (6.76, "Por resolver o validar", [
                "Validar PACK y los tres índices a escala mayor que la RAM física.",
                "Demostrar el despliegue en nube."
            ])]:
        rect(p, x, 2.13, 5.88, 3.96, "deep")
        label(p, heading, x + .23, 2.40, 5.35, "mint")
        for i, item in enumerate(items):
            y = 2.94 + i * .88
            rect(p, x + .25, y + .11, .08, .08, "mint")
            txt(p, item, x + .48, y, 5.11, .73, 18, "white")
    txt(p, "Sprints 1–6 integrados en main.", .71, 6.42, 11.85, .37, 16, "light")


def main():
    for build in (cover, format_cdr, architecture, engines, external_sort, columns, pack, queue,
                  console, before_after, index_results, pack_results, requirement_storage,
                  requirement_columns, requirement_pack, requirement_queue, requirement_web,
                  requirement_dependencies, lessons, close):
        build()
    prs.save(OUT / "LSDFMS.pptx")
    (BUILD / "slide-titles.txt").write_text("\n".join(titles) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
