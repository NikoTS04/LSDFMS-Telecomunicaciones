# Evidencia de la sustentación

Código revisado en la base `7de36b1` de `main` y con la corrección local de fechas en `fix/timestamp-units`. Las transcripciones de referencia son `.atl/professor-audio-transcript.txt` y `Meeting Transcription (3).txt`. La primera detalla el hilo por columna, el particionamiento de PACK, las dependencias y la aplicación con cola y mantenimiento. La segunda describe el conjunto multiarchivo, los registros binarios, el acceso directo y la necesidad de vincularlo a un caso de aplicación.

## Fuentes por diapositiva

| Diapositiva | Evidencia |
| --- | --- |
| 1 y 4 | `git log --first-parent --oneline main`, integraciones de los sprints 1–6 en `818139f`, `8d990be`, `e4e7148`, `d8e3de8`, `b2738a1` y `7de36b1`. `SequentialEngine.java` y `ParallelEngine.java` escriben el índice de teléfono. La igualdad del hash consta en la serie histórica de INDEX. |
| 2 | `model/CdrFormat.java` fija la cabecera en 21 bytes. `model/IndexEntry.java` fija las entradas en 20 bytes. `scripts/generate_cdr.py`, `io/BinaryFileHandler.java` y `search/ColumnSearch.java` definen los datos sintéticos, el acceso al archivo y la verificación de referencias. |
| 3 | `Main.java`, `server/ServeCommand.java`, `server/ApiRoutes.java`, `core/DatasetService.java` e `io/DatasetAccess.java`. |
| 5 | `core/ExternalIndex.java` implementa los bloques y fusiones acotadas. `docs/benchmarks/sprint5-large-index/metadata.json` registra 4.294.968.400 bytes de datos y 536.870.912 bytes de heap. Su `summary.json` registra 40.418.831 entradas de índice por motor, equivalentes a 808.376.620 bytes con el formato de 20 bytes. Los valores de la lámina son redondeos a 4 GiB y 771 MiB, con 512 MiB de heap. El resumen registra una ejecución por motor e igual SHA-256. |
| 6 | `core/ColumnIndexBuilder.java` inicia un hilo explícito por cada valor de `model/ColumnIndex.java`, espera a los tres y publica los archivos preparados. `tests/test_column_index.py` contrasta índices y búsquedas con un oráculo. |
| 7 | `core/ParallelEngine.java` y `core/PackMaintenance.java` reparten la compactación por rangos de registros alineados a cabeceras (`io/RecordRanges.java`). `io/FileCompactor.java` copia solo los activos de cada rango y valida el parcial. `PackMaintenance` concatena los parciales en orden en un único `F_1.dat`, con una fase COMMIT en el marcador. `tests/test_pack.py`, `tests/test_parallel_pack.py`, `PackFaultTest.java` y `RangeIndexTest.java` prueban equivalencia, recuperación antes y después del COMMIT y el INDEX por rangos. |
| 8 | `core/SyncQueue.java`, `core/ResultSlot.java`, `core/ReadWriteGuard.java`, `core/DatasetService.java` y `core/MaintenanceWorker.java`. Pruebas en `tests/test_mutations.py`, `tests/test_dataset_service.py` y `tests/test_server.py`. |
| 9 y 10 | Capturas reales generadas con `build/capture_demo.py`. Todas las cifras visibles provienen de `build/assets/demo-evidencia.json`, las respuestas de la API, el manifiesto sintético y los campos de prueba. Alta HTTP 201, edición y baja HTTP 200. Las versiones cambian de 1/0 a 1/1 y el registro pasa de `delta` a `index`. La búsqueda exacta se comprobó para la fecha del alta, de la edición y de un CDR generado. |
| 11 | `docs/benchmarks/sprint5-index-2GiB/{summary,metadata}.json`, obtenidos con `scripts/benchmark_index.py`. Dataset de 2.147.486.716 bytes, heap de 512 MiB, un calentamiento y cinco mediciones por configuración. Las medianas, en orden secuencial y paralelo con 1, 2, 4, 8 y 16 trabajadores, son 15,87; 14,33; 7,68; 4,70; 3,77 y 3,94 s, respectivamente. El cociente entre las medianas secuencial y de ocho trabajadores es 4,21. La medición es histórica y se realizó en Linux. |
| 12 | `build/assets/benchmark-pack-1gib-merged/w{1,2,4,8}/{summary.json,metadata.json,runs.csv}`, repetida con el PACK que fusiona en un único `F_1.dat` (commit `309a5a4`). Los datos de `benchmark-pack-1gib/` corresponden al PACK anterior por archivo y ya no se usan en la diapositiva. Prueba local con 16 archivos de entrada, 512 MiB de heap, un calentamiento y cinco mediciones por motor en cada serie. La tabla de resultados de abajo muestra la procedencia de cada mediana y aceleración. |
| 13 | Reunión 10:59–16:51 y 34:43–36:08. Archivos binarios grandes, de longitud variable y acceso directo. `CdrFormat.java`, `ColumnSearch.java`, `ExternalIndex.java`, `tests/test_java_interop.py` y `docs/benchmarks/sprint5-large-index/`. |
| 14 | Audio 00:00–00:30. Hilo por columna. `ColumnIndexBuilder.java`, `tests/test_column_index.py` y `tests/java/com/hpc/lsdfms/core/ColumnIndexTest.java`. |
| 15 | Audio 00:31–01:06. Compactación particionada y unión. `PackMaintenance.java`, `RecordRanges.java`, `tests/test_pack.py`, `PackFaultTest.java`, `RangeIndexTest.java` y benchmark de 1 GiB. El resultado físico es un único `F_1.dat`; las pruebas de fallo cubren cortes antes y después del COMMIT. |
| 16 | Audio 01:39–01:48 y reunión 43:56–45:37. Cola de peticiones y respuestas individuales. `SyncQueue.java`, `DatasetService.java`, `ResultSlot.java`, `tests/test_mutations.py` y `tests/test_server.py`. |
| 17 | Audio 01:48–02:38. CRUD y mantenimiento. `ApiRoutes.java`, `DatasetService.java`, `MaintenanceWorker.java` y capturas de las diapositivas 9–10. El servidor se probó en local. |
| 18 | Audio 01:15–01:28 y reunión 54:46–55:36. Implementación explícita. `HttpServer.java`, `SyncQueue.java`, `ColumnIndexBuilder.java`, `Makefile` y pruebas de uso de API en `tests/test_server.py` y `tests/test_mutations.py`. |
| 19 | Lecciones de los sprints 1–6 verificadas en `git log --first-parent main`, `odd/tasks/server-queue-indexes.md`, los benchmarks y la regresión de fechas. |
| 20 | Código y pruebas anteriores, evidencia del servidor local y observaciones de alcance de la sección siguiente. Los números de pie de página indican el orden de las diapositivas. |

Los archivos Java citados pertenecen a `src/com/hpc/lsdfms/`. Los nombres sin paquete en las diapositivas remiten a las rutas de esta tabla.

## Alcance y pendientes

- PACK, secuencial y paralelo, compacta rangos de registros en parciales y los une en un único `F_1.dat`. El requisito de unir las salidas limpias en un archivo queda cumplido. INDEX paralelo y la ordenación externa también reparten el trabajo por rangos. La fusión de tramos sí existe en la ordenación externa de INDEX.
- El mantenimiento web es asíncrono. Su fase de compactación usa `SequentialEngine.packLocked` y termina con los índices de columna en hilos explícitos. El comando `pack-parallel` demuestra la compactación por rangos.
- La implementación usa el JDK y tecnologías web nativas. `ParallelEngine` usa `Executors` del JDK y `ExternalIndex` usa primitivas estándar del JDK. `SyncQueue` y `ResultSlot` son monitores propios. El constructor de columnas y el servidor crean sus hilos explícitamente.
- La prueba grande acota el heap de la JVM y verifica el índice de teléfono. Queda por demostrar el flujo de PACK y los tres índices con datos que excedan la RAM física. La nube se mencionó en el audio. La demostración se ejecutó solo en el equipo local.

## Fecha y hora en milisegundos

- El generador alimenta la cabecera binaria con milisegundos desde la época Unix. `BinaryFileHandler` lee ese entero y `RecordWriter` lo escribe intacto. `CdrPayload` no contiene fecha y hora. La CLI no tiene una ruta de alta o edición y `search-range` pasa los límites numéricos sin convertir.
- `DatasetService`, `ColumnIndexBuilder` y `ColumnSearch` usan el valor de cabecera para el índice, el delta y las comparaciones. `ApiRoutes` recibe y emite el entero. `Json` lo conserva como `long`. Las dos pruebas HTTP pasaron antes del cambio y de nuevo en la suite final. Por eso la solución está en la consola, incluida su modalidad de demostración.
- En Chrome con Playwright, el paso de alta falló antes del cambio con el valor `1795620600` frente al esperado `1795620600000`. Después, la consola encontró el alta por fecha exacta, guardó y encontró la edición en `1795620600123`, y encontró un CDR generado en `1736225724280`. Una edición de la duración de ese CDR conservó el valor fraccionario original. Los formularios y la tabla muestran la precisión de milisegundos. Los registros ya guardados mantienen su valor original.
- `README.md` documenta los milisegundos de la API y de `search-range`. `tests/test_server.py` verifica el alta HTTP y su búsqueda en el delta y el índice, además de una consulta exacta de un registro generado.

Propuesta de commit para la corrección de código. `fix(web): use epoch milliseconds for CDR timestamps`

## Reproducción

Ejecute desde la raíz con Python, `python-pptx`, Pillow y ReportLab, con LibreOffice y Poppler en el PATH. El generador del guion usa Arial de macOS. Para repetir la captura local se necesitan Playwright y Google Chrome. Las capturas ya están incluidas. Si desea renovarlas, ejecute `capture_demo.py` antes de `render.py`.

```sh
P=docs/presentation-final/build
python3 -B "$P/render.py"
```

La medición local y las pruebas usaron temporales dentro de la entrega. `make test` completó 82 pruebas. Las dos pruebas HTTP focalizadas pasaron antes del cambio web y también en la suite posterior. El flujo de Chrome falló antes y pasó después con el mismo capturador. Use un directorio nuevo para cada benchmark.

```sh
P=docs/presentation-final/build/.work
mkdir -p "$P"
make build CLASSES="$PWD/$P/bench-classes"
PYTHONDONTWRITEBYTECODE=1 python3 scripts/generate_cdr.py --output "$P/pack-source-1gib" --files 16 --total-size 1GiB --min-payload 1024 --max-payload 1024 --seed 42
for count in 1 2 4 8; do
  PYTHONDONTWRITEBYTECODE=1 python3 scripts/benchmark_pack.py "$P/pack-source-1gib" --classes "$P/bench-classes" --output "$P/pack-1gib-w$count" --workers "$count" --heap 512m --warmups 1 --repetitions 5
done
TMPDIR="$PWD/$P/" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=tests python3 -m unittest -v test_server.ServerTest.test_insert_search_maintenance_flow test_server.ServerTest.test_timestamp_search_matches_generated_record
TMPDIR="$PWD/$P/" PYTHONDONTWRITEBYTECODE=1 make test CLASSES="$P/test-classes"
TMPDIR="$PWD/$P/" python3 -B docs/presentation-final/build/capture_demo.py
node --check web/app.js
```

Los diagramas de `assets/` se exportaron de figuras editables de PowerPoint. Las capturas muestran secciones de la consola servida por Java. Los PNG de revisión se renderizaron a partir de ambos PDF finales.

## Medición local de PACK

La fuente sintética contiene 1.073.758.400 bytes, repartidos en 16 archivos, y 1.027.520 registros. Los cuatro lotes se ejecutaron uno tras otro en macOS arm64. Cada lote alternó el modo secuencial y el paralelo, con un calentamiento y cinco mediciones por modo. La aceleración es el cociente de las medianas de ese lote. El reloj incluye arranque de la JVM, compactación y reindexación. La preparación de las copias y las verificaciones quedan fuera del tiempo. No se vació la caché del sistema operativo ni se instrumentaron las fases por separado.

| Trabajadores en paralelo | Mediana secuencial (s) | Mediana paralela (s) | Aceleración | Fuente |
| ---: | ---: | ---: | ---: | --- |
| 1 | 6,303 | 6,350 | 0,993× | `assets/benchmark-pack-1gib-merged/w1/` |
| 2 | 6,475 | 5,683 | 1,139× | `assets/benchmark-pack-1gib-merged/w2/` |
| 4 | 6,212 | 5,397 | 1,151× | `assets/benchmark-pack-1gib-merged/w4/` |
| 8 | 6,204 | 7,924 | 0,783× | `assets/benchmark-pack-1gib-merged/w8/` |

Esta tabla sustituye a la serie anterior (PACK por archivo: 5,461/5,527 s con 1 trabajador, 1,144× con 4 y 0,737× con 8). Se repitió con los mismos parámetros (`--files 16 --total-size 1GiB --min-payload 1024 --max-payload 1024 --seed 42`, heap de 512 MiB, un calentamiento y cinco mediciones por motor y serie), sin reducir repeticiones. El dataset y las salidas se generaron fuera del repositorio. Cada directorio conserva `summary.json`, `metadata.json` y `runs.csv`. Las medianas salen de `summary.json`. Todas las ejecuciones conservaron 821.893 activos, retiraron 205.627 marcados y recuperaron 214.880.215 bytes (204,93 MiB). Cada ejecución dejó exactamente un `F_1.dat` cuyo SHA-256 coincide con el del oráculo Python, y los cuatro lotes produjeron el mismo SHA-256 de teléfono (`c731fae3b798…`, véase `summary.json`; difiere del de la serie anterior porque las referencias apuntan ahora al `F_1.dat` unificado). El mejor cociente se observó con cuatro trabajadores (1,15×, similar al 1,14× anterior). Con ocho trabajadores, el paralelo tardó más que el secuencial (0,78×). La fusión no cambió de forma apreciable la aceleración. Estas mediciones no permiten atribuir la diferencia a una fase concreta.

## Verificación de entrega

Revisión posterior a `309a5a4`: se actualizaron las diapositivas 3, 7, 12, 15 y 20 y el guion, y se revisaron visualmente los PNG de 7, 12, 15 y 20. `make test` se ejecutó de nuevo tras el cambio de README (resultado en el informe de la tarea T4).

Se revisaron visualmente los PNG de todas las diapositivas nuevas o modificadas (9, 10 y 12–20), incluidas la 14 del primer corte y la 14 y la 20 del corte ampliado. Se acortó el título de la diapositiva 18 para mejorar el espacio antes del contenido. Se revisaron las páginas del guion con contenido actualizado y se verificaron los 20 PNG de diapositivas, las tres vistas generales y las 10 páginas del guion. El servidor quedó detenido tras la captura.

### Títulos

1. LSDFMS gestiona registros de telecomunicaciones en disco
2. El motor accede a cada CDR por archivo y posición
3. La consola y la línea de comandos comparten el motor
4. Ambos motores generan el mismo índice de teléfono
5. La ordenación externa permite superar el heap
6. Cada columna se indexa en su propio hilo
7. PACK compacta por rangos y deja un único F_1.dat
8. La cola sincronizada ordena las mutaciones
9. La consola permite buscar, insertar, editar y eliminar
10. El mantenimiento vuelve a alinear datos e índices
11. INDEX bajó de 15,87 a 3,77 s con 8 trabajadores
12. PACK aceleró 1,15× con 4 trabajadores
13. Los índices dan acceso directo a CDR en disco
14. Un hilo por columna ejecuta tareas independientes
15. PACK compacta por rangos y deja un único archivo
16. La cola coordina solicitudes y sus respuestas
17. La consola refleja cambios tras reindexar
18. El proyecto implementa sus componentes clave
19. Los sprints dejaron tres lecciones de ingeniería
20. El ciclo completo funciona en un servidor local

### Inventario en bytes

| Archivo | Bytes |
| --- | ---: |
| `LSDFMS-speech.pdf` | 2846140 |
| `LSDFMS.pdf` | 573876 |
| `LSDFMS.pptx` | 317760 |
| `build/assets/benchmark-pack/manifest.json` | 1679 |
| `build/assets/benchmark-pack/metadata.json` | 22248 |
| `build/assets/benchmark-pack/runs.csv` | 2191 |
| `build/assets/benchmark-pack/summary.json` | 1052 |
| `build/assets/benchmark-pack-1gib/w1/metadata.json` | 24464 |
| `build/assets/benchmark-pack-1gib/w1/runs.csv` | 2175 |
| `build/assets/benchmark-pack-1gib/w1/summary.json` | 1050 |
| `build/assets/benchmark-pack-1gib/w2/metadata.json` | 24464 |
| `build/assets/benchmark-pack-1gib/w2/runs.csv` | 2174 |
| `build/assets/benchmark-pack-1gib/w2/summary.json` | 1048 |
| `build/assets/benchmark-pack-1gib/w4/metadata.json` | 24464 |
| `build/assets/benchmark-pack-1gib/w4/runs.csv` | 2181 |
| `build/assets/benchmark-pack-1gib/w4/summary.json` | 1050 |
| `build/assets/benchmark-pack-1gib/w8/metadata.json` | 24464 |
| `build/assets/benchmark-pack-1gib/w8/runs.csv` | 2179 |
| `build/assets/benchmark-pack-1gib/w8/summary.json` | 1051 |
| `build/assets/benchmark-pack-1gib-merged/w1/metadata.json` | 24063 |
| `build/assets/benchmark-pack-1gib-merged/w1/runs.csv` | 2175 |
| `build/assets/benchmark-pack-1gib-merged/w1/summary.json` | 1056 |
| `build/assets/benchmark-pack-1gib-merged/w2/metadata.json` | 24063 |
| `build/assets/benchmark-pack-1gib-merged/w2/runs.csv` | 2180 |
| `build/assets/benchmark-pack-1gib-merged/w2/summary.json` | 1060 |
| `build/assets/benchmark-pack-1gib-merged/w4/metadata.json` | 24063 |
| `build/assets/benchmark-pack-1gib-merged/w4/runs.csv` | 2185 |
| `build/assets/benchmark-pack-1gib-merged/w4/summary.json` | 1060 |
| `build/assets/benchmark-pack-1gib-merged/w8/metadata.json` | 24063 |
| `build/assets/benchmark-pack-1gib-merged/w8/runs.csv` | 2184 |
| `build/assets/benchmark-pack-1gib-merged/w8/summary.json` | 1062 |
| `build/assets/cola-y-servicio.png` | 67229 |
| `build/assets/compactacion-por-archivo.png` | 71595 |
| `build/assets/consola-registros.png` | 96146 |
| `build/assets/demo-evidencia.json` | 3120 |
| `build/assets/estado-desactualizado.png` | 65789 |
| `build/assets/estado-reindexado.png` | 67911 |
| `build/assets/flujo-del-motor.png` | 65252 |
| `build/assets/hilos-por-columna.png` | 47447 |
| `build/assets/ordenacion-externa.png` | 34137 |
| `build/capture_demo.py` | 8729 |
| `build/evidencia.md` | 17579 |
| `build/generate.py` | 28456 |
| `build/generate_speech.py` | 17126 |
| `build/preview/overview-a.png` | 582488 |
| `build/preview/overview-b.png` | 400689 |
| `build/preview/overview-c.png` | 404761 |
| `build/preview/slide-01.png` | 96074 |
| `build/preview/slide-02.png` | 137829 |
| `build/preview/slide-03.png` | 131235 |
| `build/preview/slide-04.png` | 132121 |
| `build/preview/slide-05.png` | 130433 |
| `build/preview/slide-06.png` | 133069 |
| `build/preview/slide-07.png` | 152558 |
| `build/preview/slide-08.png` | 128862 |
| `build/preview/slide-09.png` | 171604 |
| `build/preview/slide-10.png` | 175490 |
| `build/preview/slide-11.png` | 129473 |
| `build/preview/slide-12.png` | 151454 |
| `build/preview/slide-13.png` | 132287 |
| `build/preview/slide-14.png` | 106002 |
| `build/preview/slide-15.png` | 136519 |
| `build/preview/slide-16.png` | 112397 |
| `build/preview/slide-17.png` | 134420 |
| `build/preview/slide-18.png` | 130615 |
| `build/preview/slide-19.png` | 132096 |
| `build/preview/slide-20.png` | 127641 |
| `build/render.py` | 2707 |
| `build/slide-titles.txt` | 968 |
| `build/speech-preview/guion-01.png` | 214935 |
| `build/speech-preview/guion-02.png` | 224471 |
| `build/speech-preview/guion-03.png` | 223567 |
| `build/speech-preview/guion-04.png` | 232390 |
| `build/speech-preview/guion-05.png` | 234537 |
| `build/speech-preview/guion-06.png` | 256036 |
| `build/speech-preview/guion-07.png` | 200730 |
| `build/speech-preview/guion-08.png` | 191568 |
| `build/speech-preview/guion-09.png` | 205635 |
| `build/speech-preview/guion-10.png` | 216113 |
