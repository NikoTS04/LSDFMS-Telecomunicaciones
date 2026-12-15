"""Build the Spanish speaker script from the corresponding slide titles and previews."""

from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph


BUILD = Path(__file__).resolve().parent
OUT = BUILD.parent
FONTS = Path("/System/Library/Fonts/Supplemental")
INK = HexColor("#102638")
BODY = HexColor("#284456")
TEAL = HexColor("#00685B")
PAPER = HexColor("#F7FAFA")
RULE = HexColor("#CADCE2")

SECTIONS = [
    (
        "LSDFMS estudia cómo gestionar registros de telecomunicaciones en un conjunto de archivos locales. "
        "Un CDR, o registro de detalle de comunicaciones, describe una llamada, un mensaje o una sesión de datos. "
        "El proyecto genera registros sintéticos con esa estructura, construye índices para consultarlos y ejecuta "
        "PACK para recuperar espacio. La consola web permite probar el ciclo completo con el mismo motor. "
        "Durante la exposición veremos qué trabajo se ejecuta en paralelo y qué garantías comprobamos en las pruebas.",
        "Empecemos por la forma en que el motor encuentra un registro.",
    ),
    (
        "Los datos se conservan en archivos binarios, con una cabecera fija por registro y un contenido de longitud "
        "variable. La cabecera contiene la marca de borrado, la longitud, el teléfono y la fecha y hora. "
        "El índice almacena la clave junto con el identificador del archivo y la posición en bytes. "
        "La búsqueda binaria localiza el rango en el índice. Luego el motor se posiciona directamente en cada archivo "
        "y verifica que el registro corresponda a la referencia y siga activo.",
        "Ese acceso directo está disponible en la línea de comandos y en la consola.",
    ),
    (
        "Desde la consola, el navegador envía peticiones HTTP al servidor Java, que interpreta la ruta y delega en "
        "DatasetService. El servicio organiza la búsqueda, los cambios y el mantenimiento. Desde la línea de "
        "comandos se pueden invocar directamente las operaciones del motor para comparar implementaciones o "
        "recuperar un mantenimiento interrumpido. En ambos caminos, el almacenamiento sigue compuesto por archivos "
        "locales. El bloqueo cooperativo del dataset controla el acceso de los componentes que respetan ese protocolo.",
        "La ruta directa permite comparar el motor secuencial con el paralelo.",
    ),
    (
        "El primer sprint entregó INDEX secuencial y búsqueda. El segundo incorporó PACK y recuperación. "
        "Los sprints siguientes añadieron INDEX paralelo, PACK paralelo, ordenación externa y finalmente el "
        "servidor con la consola. Para comparar INDEX, la ruta secuencial sirve de referencia. La paralela reparte "
        "archivos para escanear y extraer cabeceras, y combina las tuplas ordenadas. Ambos caminos escriben el mismo "
        "formato y orden de salida. El hash del índice de teléfono permite contrastarlos byte a byte.",
        "Cuando el índice supera el presupuesto de trabajo, el algoritmo cambia de estrategia.",
    ),
    (
        "La ordenación externa reserva espacio para tuplas y búferes. El motor lee bloques, los ordena y guarda "
        "tramos temporales. Después fusiona grupos de tamaño acotado hasta producir un solo índice ordenado. "
        "La evidencia histórica usa aproximadamente cuatro gibibytes de datos. El índice de teléfono ocupó "
        "setecientos setenta y un mebibytes, con un heap máximo de quinientos doce. Cada motor se ejecutó una vez "
        "y produjo el mismo hash. Esta prueba establece la viabilidad bajo el límite de heap. La RAM física del "
        "equipo es una magnitud distinta.",
        "En la versión integrada, también se pueden construir varios índices al mismo tiempo.",
    ),
    (
        "Aquí la unidad de trabajo es la columna. ColumnIndexBuilder inicia un hilo de Java distinto para teléfono, "
        "fecha y hora, y tamaño del contenido. Cada hilo lee las cabeceras, extrae su clave y prepara su propio "
        "archivo. El constructor espera a que terminen todos antes de publicar; si alguno falla durante la "
        "construcción, interrumpe a los demás. El presupuesto de la ordenación externa se reparte entre los hilos. "
        "La búsqueda exacta y la búsqueda por rango abren el índice solicitado.",
        "En PACK, cada tarea recibe una partición de datos. Así se aplica el paralelismo de datos.",
    ),
    (
        "En el comando PACK paralelo, cada partición es un rango de registros alineado a las cabeceras. Los "
        "trabajadores copian los activos de cada rango a un parcial limpio y validan el resultado. Luego los "
        "parciales se concatenan en orden y el dataset queda como un único archivo F_1.dat. "
        "Como las posiciones pueden cambiar, se invalidan los índices anteriores y se reconstruyen los tres. "
        "Un marcador persistente registra la fase, incluido el COMMIT, y permite recuperar el conjunto tras un fallo. "
        "El servidor usa la compactación secuencial en segundo plano, seguida de la indexación por columnas.",
        "Veamos cómo el servicio coordina los cambios que provocan ese mantenimiento.",
    ),
    (
        "Varias conexiones pueden enviar altas, ediciones o bajas. Cada petición de escritura entra en una cola "
        "FIFO acotada, implementada como monitor con synchronized, wait y notifyAll. Un hilo aplicador toma "
        "las solicitudes y realiza una escritura a la vez. ResultSlot comunica al cliente el resultado o el error "
        "de su operación. Las búsquedas consultan el índice y el delta de registros añadidos. Tras una pausa en las "
        "mutaciones, el hilo de mantenimiento adquiere acceso exclusivo, compacta y reconstruye los índices.",
        "En la consola podemos observar esos estados con peticiones reales.",
    ),
    (
        "Esta captura proviene del servidor Java ejecutado localmente. El servidor acepta conexiones mediante "
        "ServerSocket y abre un hilo por conexión. El código del proyecto interpreta HTTP y genera el JSON de las "
        "respuestas. En la consola podemos buscar, insertar y usar las acciones de cada resultado para editar o "
        "eliminar. También podemos consultar el estado o solicitar mantenimiento. La prueba del navegador completó "
        "las cuatro operaciones. La búsqueda exacta por fecha y hora encontró un CDR creado en la consola y otro "
        "del conjunto generado, con precisión de milisegundos.",
        "Comparemos el estado inmediatamente después del alta y al terminar el mantenimiento.",
    ),
    (
        "A la izquierda, acabamos de insertar un registro. Los datos avanzaron a la versión uno y el índice seguía "
        "en la cero. La búsqueda encontraba el alta en el delta. A la derecha, tras el mantenimiento automático, "
        "ambas versiones quedaron en uno. PACK retiró los registros marcados que estaban en el conjunto y el alta "
        "pasó a encontrarse en el índice, con una posición distinta. La consola actualizó la búsqueda cuando "
        "detectó ese cambio. Los estados y las respuestas quedaron registrados como evidencia.",
        "Esta demostración comprueba el flujo funcional. Para el rendimiento usamos mediciones separadas.",
    ),
    (
        "Esta serie histórica mide INDEX de teléfono en un conjunto de dos gibibytes con un heap máximo de "
        "quinientos doce mebibytes. Se realizaron cinco mediciones por configuración. La mediana secuencial "
        "fue de 15,87 segundos. Con ocho trabajadores, la mediana bajó a 3,77 segundos y el cociente entre ambos "
        "tiempos fue 4,21. Con dieciséis trabajadores la mediana subió a 3,94 segundos. Las configuraciones "
        "produjeron el mismo hash. El tiempo abarca el proceso completo, incluido el arranque de la JVM. "
        "La caché del sistema operativo no se controló.",
        "La compactación presenta un resultado diferente en la medición local.",
    ),
    (
        "Para esta entrega repetimos la medición de PACK, ya con la unión en un único archivo, con una fuente de "
        "un gibibyte repartida en dieciséis archivos y un heap máximo de quinientos doce mebibytes. Para cada cantidad de trabajadores se volvió a "
        "ejecutar el secuencial sobre copias nuevas de la misma fuente. Cada mediana resume cinco mediciones y la "
        "aceleración divide las medianas de esa misma fila. Todas las ejecuciones preservaron el contenido activo "
        "del F_1.dat unificado y coincidieron en el índice de teléfono. La mayor aceleración fue de 1,15 con cuatro "
        "trabajadores. Con ocho, el paralelo tardó 7,92 segundos y el secuencial de esa serie tardó 6,20. "
        "El tiempo incluye la reindexación y la caché del sistema operativo quedó sin controlar.",
        "Revisemos los requisitos del profesor y la evidencia de cada uno.",
    ),
    (
        "En la reunión se pidió trabajar con varios archivos binarios grandes, registros de longitud variable y "
        "acceso directo. Los CDR sintéticos representan servicios de telecomunicaciones. Los índices guardan el "
        "archivo y la posición en bytes, que ColumnSearch utiliza para verificar el registro. Las pruebas de "
        "interoperabilidad comprueban el formato. ExternalIndex divide el trabajo para producir en disco un índice "
        "mayor que el heap de Java. Probar el procesamiento por encima de la RAM física sigue pendiente.",
        "El audio precisó cómo repartir la construcción de índices.",
    ),
    (
        "El profesor pidió un hilo por columna porque las columnas no tienen dependencia funcional entre sí. "
        "ColumnIndexBuilder asigna un Thread explícito a cada clave y reúne los resultados al finalizar las "
        "tareas. La prueba genera y comprueba los índices de teléfono, fecha y hora, y tamaño. También contrasta "
        "los resultados con un oráculo y cubre fallos en la construcción.",
        "PACK toma como unidad de trabajo una partición, en lugar de una columna.",
    ),
    (
        "Para PACK, el profesor propuso quitar los registros marcados en particiones y unir las salidas limpias "
        "en un archivo. Ahora se cumple completo. Cada tarea compacta un rango de registros, el motor concatena "
        "los parciales en un único F_1.dat y reconstruye los índices del conjunto. El benchmark comprueba los "
        "activos del archivo unificado y las pruebas cubren equivalencia y recuperación antes y después del COMMIT.",
        "La coordinación de peticiones se comprueba en el servicio.",
    ),
    (
        "En la reunión se pidió una cola para recibir peticiones de varios clientes y devolver la respuesta de "
        "cada una. SyncQueue es un monitor propio y DatasetService serializa las mutaciones mediante un hilo "
        "aplicador. Cada solicitud tiene un ResultSlot que entrega el resultado o el error. Las pruebas de cola "
        "ejercitan productores concurrentes y la prueba HTTP verifica la consistencia de los conteos con varios "
        "clientes.",
        "La consola conecta esas operaciones con el ciclo de mantenimiento.",
    ),
    (
        "El profesor pidió una interfaz sencilla con alta, baja, edición y búsqueda. También pidió que los "
        "cambios se vieran reflejados tras compactar y reindexar. ApiRoutes conecta la consola con DatasetService "
        "y MaintenanceWorker ejecuta el mantenimiento. Las capturas muestran la transición de Delta a Índice y "
        "la prueba del navegador verifica el CRUD y las consultas exactas por fecha. El flujo se ejecutó en un "
        "servidor local. El despliegue en nube citado en el audio sigue pendiente.",
        "El último criterio se refiere a cómo se implementaron los componentes.",
    ),
    (
        "El profesor pidió implementar el proyecto sin frameworks ni bibliotecas que resolvieran el ejercicio. "
        "El servidor interpreta HTTP sobre ServerSocket, la cola usa un monitor propio y la indexación por "
        "columna crea sus hilos explícitamente. El Makefile compila mediante javac y la web utiliza tecnologías "
        "nativas. El motor paralelo que se ejecuta desde la línea de comandos sí usa Executors del JDK. "
        "Las pruebas verifican las restricciones de API para el servidor y la cola.",
        "La evolución del proyecto permite extraer tres lecciones.",
    ),
    (
        "Los sprints iniciales consolidaron el acceso directo y mostraron que compactar cambia las posiciones. "
        "Eso obligó a reconstruir índices y prever la recuperación. Los siguientes sprints demostraron que el "
        "reparto de trabajo y el uso de memoria deben medirse por separado. La ordenación externa resuelve el "
        "límite del heap, y el benchmark de PACK permite comparar configuraciones concretas. El sprint del "
        "servidor y su seguimiento mostraron que las unidades también son parte del contrato entre la interfaz "
        "y el motor. La corrección se comprobó en el navegador y desde la API.",
        "Cierro con lo demostrado y las validaciones pendientes.",
    ),
    (
        "El proyecto integrado permite consultar, cambiar y compactar CDR desde un servidor local. Tenemos evidencia "
        "de acceso directo, de un índice mayor que el heap y de ambos tipos de paralelismo. La consola conserva "
        "los milisegundos al buscar registros generados y al guardar altas o ediciones. La compactación ya deja un único archivo. Queda medir PACK y los "
        "tres índices cuando los datos superen la RAM física y probar el despliegue en nube.",
        "Gracias. Podemos revisar las pruebas o repetir el flujo en la consola.",
    ),
]


def paragraph(pdf, value, x, y, width, style):
    block = Paragraph(escape(value), style)
    _, height = block.wrap(width, A4[1])
    block.drawOn(pdf, x, y - height)
    return y - height


def text(pdf, value, x, y, font="Arial", size=10, color=INK):
    pdf.setFont(font, size)
    pdf.setFillColor(color)
    pdf.drawString(x, y, value)


def rule(pdf, y):
    pdf.setStrokeColor(RULE)
    pdf.line(42, y, A4[0] - 42, y)


def draw_section(pdf, index, top, title, body, transition):
    thumbnail = BUILD / "preview" / f"slide-{index:02}.png"
    pdf.drawImage(str(thumbnail), 42, top - 104, width=140, height=78.75)
    text(pdf, f"DIAPOSITIVA {index:02}", 42, top - 13, "ArialBold", 8, TEAL)
    x, width = 201, A4[0] - 243
    title_style = ParagraphStyle("title", fontName="ArialNarrow", fontSize=20, leading=22,
                                 textColor=INK)
    body_style = ParagraphStyle("body", fontName="Arial", fontSize=11, leading=15,
                                textColor=BODY)
    transition_style = ParagraphStyle("transition", fontName="ArialItalic", fontSize=10, leading=13,
                                      textColor=INK)
    y = paragraph(pdf, title, x, top, width, title_style) - 11
    y = paragraph(pdf, body, x, y, width, body_style) - 15
    text(pdf, "CIERRE" if index == len(SECTIONS) else "TRANSICIÓN", x, y, "ArialBold", 8, TEAL)
    y = paragraph(pdf, transition, x, y - 7, width, transition_style)
    assert y >= top - 291, (index, y)


def main():
    for alias, name in [("Arial", "Arial.ttf"), ("ArialBold", "Arial Bold.ttf"),
                        ("ArialItalic", "Arial Italic.ttf"), ("ArialNarrow", "Arial Narrow Bold.ttf")]:
        pdfmetrics.registerFont(TTFont(alias, str(FONTS / name)))
    titles = (BUILD / "slide-titles.txt").read_text(encoding="utf-8").splitlines()
    assert len(titles) == len(SECTIONS) and len(titles) % 2 == 0
    pdf = canvas.Canvas(str(OUT / "LSDFMS-speech.pdf"), pagesize=A4, pageCompression=1)
    pdf.setTitle("LSDFMS · Guion de sustentación")
    pdf.setAuthor("Proyecto LSDFMS")
    page_width, page_height = A4
    for i in range(0, len(titles), 2):
        pdf.setFillColor(PAPER)
        pdf.rect(0, 0, page_width, page_height, stroke=0, fill=1)
        pdf.setFillColor(TEAL)
        pdf.rect(42, 797, 18, 4, stroke=0, fill=1)
        text(pdf, "LSDFMS  /  TELECOMUNICACIONES", 67, 795, "ArialBold", 9, TEAL)
        text(pdf, "Guion de sustentación", 42, 758, "ArialNarrow", 27)
        rule(pdf, 740)
        draw_section(pdf, i + 1, 714, titles[i], *SECTIONS[i])
        rule(pdf, 401)
        draw_section(pdf, i + 2, 376, titles[i + 1], *SECTIONS[i + 1])
        rule(pdf, 51)
        text(pdf, "PROGRAMACIÓN CONCURRENTE Y PARALELA", 42, 31, "ArialBold", 8, TEAL)
        pdf.setFont("Arial", 9)
        pdf.setFillColor(INK)
        pdf.drawRightString(page_width - 42, 31, f"{i // 2 + 1} / {len(titles) // 2}")
        pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    main()
