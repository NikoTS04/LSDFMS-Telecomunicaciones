# LSDFMS · Telecomunicaciones

Base para un motor de gestión de archivos CDR masivos en **Java 17+, sin dependencias externas**.
La [especificación técnica](docs/especificacion-tecnica.md) describe el objetivo completo;
el sprint 4 completa INDEX/PACK paralelos, búsqueda y recuperación de mantenimiento.

## Documentación y planificación

- [Plan de cinco sprints hasta la entrega completa](docs/plan-sprints.md).
- [Contrato, límites y evidencia del sprint 1](docs/sprint-1.md).
- [PACK, exclusión y recuperación del sprint 2](docs/sprint-2.md).
- [Contrato de INDEX paralelo y medición del sprint 3](docs/sprint-3.md).
- [Resultados y evidencia del hito del 50%](docs/resultados-50.md).
- [PACK paralelo, recuperación y evidencia del sprint 4](docs/sprint-4.md).
- [Skills recomendadas y criterios de selección](docs/skills-recomendadas.md).
- [Dónde se utilizaría el motor, con un ejemplo de telecomunicaciones](docs/aplicaciones-del-motor.md).

## Requisitos

- JDK 17 o superior (`java` y `javac`).
- Python 3.10 o superior, únicamente biblioteca estándar.
- GNU Make para los comandos abreviados (opcional).

## Inicio rápido

```sh
make build
make generate  # 8 archivos, al menos 8 MiB en total; no sobrescribe datos
make inspect   # lee las cabeceras en Java y muestra totales
make test      # pruebas Python e interoperabilidad Python → Java
```

Sin Make, desde la raíz del repositorio:

```sh
mkdir -p build/classes
javac --release 17 -encoding UTF-8 -Xlint:all -Werror -d build/classes $(find src -name '*.java')
python3 scripts/generate_cdr.py --output data --files 8 --total-size 8MiB
java -cp build/classes com.hpc.lsdfms.Main inspect data
python3 -m unittest discover -s tests -v
```

## INDEX y búsqueda (sprint 1)

Después de `make generate`:

```sh
java -cp build/classes com.hpc.lsdfms.Main index data
java -cp build/classes com.hpc.lsdfms.Main search data 51987654321
```

`index` omite borrados y ordena tuplas completas por teléfono, fileId y offset;
reemplaza el índice anterior solo tras escritura completa, cierre y movimiento
atómico. `search` devuelve todas las coincidencias verificadas en TSV, seguidas de
`TOTAL`; cero coincidencias es éxito. El payload se muestra como UTF-8 con escapes
para barra inversa, tabulaciones y saltos de línea.

### Índices por columna y búsqueda por rango

```sh
java -cp build/classes com.hpc.lsdfms.Main index-columns data
java -cp build/classes com.hpc.lsdfms.Main search-range data timestamp 1735689600000 1735693200000 100
```

`index-columns` construye `index_phone.idx`, `index_timestamp.idx` e `index_size.idx`
(tamaño del payload) con un hilo explícito por columna (`lsdfms-index-<columna>`), usando
la misma ordenación externa acotada y el mismo formato de 20 bytes. Si un hilo falla se
cancelan los demás y se conserva el conjunto anterior; los archivos finales se reemplazan
solo cuando los tres están completos. `search-range <dir> <phone|timestamp|size> <lo> <hi> [límite]`
consulta el rango cerrado [lo, hi] (búsqueda exacta con `lo = hi`) y omite los registros
borrados después de indexar; con límite, `TOTAL` indica `TRUNCADO` si había más. `pack` y
`pack-parallel` reconstruyen ahora los tres índices; `index` e `index-parallel` siguen
actualizando solo el de teléfono. Para `timestamp`, ambos límites son milisegundos desde la época Unix.

Salidas: `0` éxito, `1` error de datos/I/O o presupuesto de memoria, `2` argumentos
inválidos. Las operaciones se excluyen mediante un bloqueo cooperativo por dataset.
No modificar los `.dat` externamente entre indexación y consulta; reconstruir el
índice después de cualquier cambio.

La ruta en memoria utiliza dos pasadas y arreglos primitivos. Cuando no cabe en
el presupuesto, la ruta automática usa runs y merge externo (sprint 5 en curso).
El modo forzado `memory` sigue rechazando excesos sin sustituir el índice.
Una consulta materializa solo
un payload a la vez (límite individual de un cuarto del heap máximo).
Ver [contrato y límites](docs/sprint-1.md).

## PACK y recuperación (sprint 2)

PACK modifica los archivos: usar una copia del dataset si se necesita conservar
los originales. El `manifest.json` del generador se conserva como evidencia de la
generación, no se actualiza y ya no describe los tamaños/conteos tras compactar.

```sh
java -cp build/classes com.hpc.lsdfms.Main pack data
# Solo si quedó mantenimiento pendiente tras un error:
java -cp build/classes com.hpc.lsdfms.Main recover data
```

`pack` elimina físicamente los borrados, conserva los bytes/orden de los activos,
fusiona el resultado en un único `F_1.dat` (los demás `F_n.dat` desaparecen) y
reconstruye INDEX automáticamente. Imprime bytes antes/después/recuperados y
activos. Repetirlo sin nuevos borrados recupera cero bytes.

Todas las operaciones (incluidas búsquedas e inspección) usan `.lsdfms.lock`;
si otro proceso/hilo posee el bloqueo, fallan sin esperar. **No borrar ese archivo**.
El marcador persistente `.lsdfms-maintenance` bloquea INDEX y búsquedas hasta
completar la recuperación. `inspect` permite diagnosticar bajo exclusión.

Ante fallo, corregir espacio/permisos/datos y ejecutar `recover`; no quitar el
marcador manualmente. El marcador registra la fase: antes del COMMIT no cambió nada visible,
así que `recover` descarta los temporales y rehace PACK; tras el COMMIT el `F_1.dat` unificado
ya está completo y verificado, y `recover` solo termina el intercambio y reindexa.
Los temporales de una caída abrupta no se reutilizan ni se borran automáticamente.
Ver [procedimiento, garantías y límites](docs/sprint-2.md).

## INDEX paralelo (sprint 3)

```sh
java -Xmx1g -cp build/classes com.hpc.lsdfms.Main index-parallel data 4
```

Acepta 1–256 trabajadores, limitados al número de rangos de registros. Cuenta y extrae
cabeceras por rango, ordena runs de tuplas primitivas en paralelo y las mezcla
con un arreglo auxiliar. Produce el mismo `index_phone.idx` que el baseline.
Los errores cancelan tareas y esperan su terminación antes de liberar el dataset.
Rechaza mantenimiento pendiente y conserva el índice anterior si no puede terminar.

El presupuesto de memoria de la ruta interna incluye ambos juegos de arreglos
(40 bytes por activo); la ruta externa divide bloques y limita fan-in/trabajos.
`pack`/`recover` conservan el baseline secuencial; los comandos
con sufijo `-parallel` usan el motor concurrente.

Comparativa reproducible en un directorio de resultados **nuevo**:

```sh
make build
python3 scripts/generate_cdr.py --output data/sprint3-2gib --files 8 --total-size 2GiB --deleted-ratio 0.20 --seed 42
python3 scripts/benchmark_index.py data/sprint3-2gib --output docs/benchmarks/mi-ejecucion --workers 4 --heap 1g --warmups 1 --repetitions 5
```

No ejecutar PACK ni otros procesos sobre ese dataset durante el benchmark.
El script guarda entorno, comandos, tiempos crudos, RSS mediante POSIX wait4
(o GNU time si está disponible),
hashes, validación de orden/conteos y muestreo reproducible de referencias.
No vacía la caché del SO. Los tiempos incluyen el arranque de una JVM por ejecución,
ambas pasadas, ordenación, escritura y `force`; las verificaciones quedan fuera.
La generación masiva y el benchmark son explícitos, nunca parte de `make test`.

## PACK paralelo (sprint 4)

```sh
java -Xmx1g -cp build/classes com.hpc.lsdfms.Main pack-parallel data 4
# Solo si hay mantenimiento pendiente, también recuperable con "recover":
java -Xmx1g -cp build/classes com.hpc.lsdfms.Main recover-parallel data 4
```

Divide el dataset en rangos de registros alineados a cabeceras (no por archivo),
compacta cada rango en paralelo a un parcial limpio, concatena los parciales en orden
en un único `F_1.dat` y reconstruye INDEX en paralelo sin liberar el bloqueo entre
fases. Usa 1–256 trabajadores, limitados por el número de rangos. INDEX paralelo y la
ordenación externa también reparten el trabajo por esos rangos, de modo que un
`F_1.dat` único sigue usando todos los hilos.
Comparte el protocolo seguro del baseline: marcador persistente con fases hasta el COMMIT,
invalidación previa, temporales verificados, `force`, intercambio y reindexación final.

Ante fallo cancela y espera a los trabajadores; antes del COMMIT se conservan los
originales, después ya existe el `F_1.dat` unificado, y las consultas quedan
bloqueadas hasta recuperar. Los modos de
recuperación secuencial y paralelo son intercambiables. No borrar el lock ni el marcador.
Reservar disco para hasta `p` temporales simultáneos, además de índices y respaldos.
Ver [garantías y límites](docs/sprint-4.md).

Comparativa PACK → INDEX sobre copias nuevas, conservando la fuente:

```sh
python3 scripts/generate_cdr.py --output data/sprint4-pack-64mib --files 8 --total-size 64MiB --seed 42
python3 scripts/benchmark_pack.py data/sprint4-pack-64mib --output docs/benchmarks/mi-pack --workers 4 --heap 1g --warmups 1 --repetitions 5
```

Usar directorios nuevos. Preparación de copias y verificaciones quedan fuera del
tiempo medido. El script compara el `F_1.dat` unificado contra un oráculo
Python y verifica índices; guarda tiempos y recursos crudos.
Si el benchmark se interrumpe, `--resume` continúa únicamente si coinciden fuentes,
clases y configuración; archiva y repite ejecuciones sin evidencia completa.
Los resultados y sus limitaciones están en [sprint-4.md](docs/sprint-4.md).

## Servidor web de demostración

Aplicación web sencilla sobre el motor: las mutaciones (alta, edición y baja) se encolan en una
cola sincronizada escrita a mano y las aplica un único hilo; un proceso en segundo plano ejecuta
PACK y reindexa tras los cambios. El servidor usa `java.net.ServerSocket` (un hilo por conexión),
sin `com.sun.net.httpserver` ni frameworks.

```sh
make build
make generate   # si aún no existe el dataset en data/
java -cp build/classes com.hpc.lsdfms.Main serve data --port 8080
# o simplemente: make serve
```

Abra <http://127.0.0.1:8080>. Opciones: `--port N` (0 elige un puerto libre; la línea inicial
`SERVIDOR<TAB>host:puerto` indica el real), `--host H` (por defecto `127.0.0.1`), `--web DIR`
(por defecto `web`, relativo al directorio de trabajo) y `--debounce-ms N` (espera antes del
mantenimiento automático; por defecto 5000). `Ctrl+C` cierra el servidor y el servicio con orden.

API JSON: `GET /api/status`, `GET /api/search?col=phone|timestamp|size&lo=&hi=&limit=`,
`POST|PUT|DELETE /api/records`, `POST /api/maintenance`. Los errores se devuelven como
`{"error": "..."}` con 400 (entrada inválida), 404, 405, 409 (registro ya borrado o referencia
obsoleta), 413 (cuerpo mayor de 1 MiB), 431 (cabeceras mayores de 16 KiB), 500 o 503 (cola
saturada). Tras un mantenimiento los offsets cambian: el cliente debe repetir la búsqueda
cuando `indexVersion` cambie.

Cada registro devuelto por búsquedas, altas y ediciones incluye `referenceVersion`,
un token opaco de la generación de ubicaciones. **PUT** requiere ese campo en el
JSON; **DELETE** lo requiere en la query, junto con `fileId` y `offset`.
Debe reenviarse el token del registro consultado, no uno obtenido de una consulta
posterior. El servidor comprueba el token bajo exclusión al aplicar la mutación:
una referencia anterior a PACK, recuperación o reinicio devuelve **409** sin
modificar datos; un token omitido devuelve **400**. Repetir la búsqueda antes de
reintentar. PACK invalida referencias incluso sin cambios en `indexVersion`.
El token no es una credencial de acceso.
Al abrir el servicio se reconstruyen los tres índices (salvo mantenimiento
pendiente), para incluir escrituras persistidas cuyo delta en memoria se perdió
al reiniciar. Esto añade trabajo de indexación al arranque.

## Docker y despliegue gratuito en Render

### Pestaña Procesos

La navegación incluye **Consola CDR** (`/`) y **Procesos** (`/processes`).
El panel tiene HTML/CSS/JS propios: la consola y su contrato de API permanecen
compatibles. Muestra fases reales de INDEX y PACK, nombres de hilos, tiempos
monotónicos por carril, heap JVM, registros, tamaños y entradas de los índices
antes/después. La ordenación externa se informa como una fase agrupada; los
tiempos concurrentes no deben sumarse como si fueran secuenciales.

Se conservan hasta 20 ejecuciones y 128 eventos por ejecución en memoria.
**Repetir fases** permite recorrer los eventos con Anterior/Siguiente: es una
repetición de evidencia, no una nueva ejecución ni una ralentización del motor.
El historial no sobrevive a un reinicio. No se registra un evento por CDR.

Para habilitar los nuevos controles, configure **`LSDFMS_ADMIN_TOKEN`** con una
clave larga aleatoria en el entorno del servidor (en Render: Environment).
Introduzca esa clave en la pestaña Procesos; no se almacena en localStorage,
cookies ni URLs. Sin configurar la variable, el panel es de solo lectura.
Use HTTPS fuera de localhost.

El **modo manual** pausa futuros ciclos automáticos para observar borrados y
delta. No cancela trabajo en curso ni solicitudes manuales ya aceptadas.
**INDEX** reconstruye los tres índices y vacía el delta sin cambiar los datos,
borrados lógicos, offsets ni `referenceVersion`. **PACK + INDEX** compacta
secuencialmente, unifica y reconstruye las tres columnas concurrentemente.
Volver a automático permite procesar cambios pendientes.

API adicional:

| Método y ruta | Función |
| --- | --- |
| `GET /api/processes` | Estado del panel e historial; no espera el bloqueo del dataset. |
| `POST /api/processes/mode` | JSON `{"manual":true}` o `false`. |
| `POST /api/processes/index` | Solicita INDEX; devuelve 202, o 409 si ya hay trabajo. |
| `POST /api/processes/pack` | Solicita PACK + INDEX; solicitudes repetidas se fusionan. |

Los POST requieren `Authorization: Bearer <LSDFMS_ADMIN_TOKEN>`.
**Esto no agrega autenticación a la API CDR anterior ni a
`POST /api/maintenance`**, conservados por compatibilidad. No es una protección
completa del servicio: esos endpoints siguen permitiendo modificar datos.
No publicar información real ni considerar el modo manual un control de acceso.

Los observadores de fases no modifican los algoritmos ni introducen pausas.
Heap no es RSS; no se mide CPU ni I/O físico.

### Laboratorio comparativo

En la misma pestaña **Procesos**, el laboratorio compara INDEX de teléfono
secuencial/paralelo por rangos, o PACK + los tres índices. Está deshabilitado
por defecto. En Render configure:

```text
LSDFMS_ADMIN_TOKEN=<clave larga aleatoria>
LSDFMS_LAB_ENABLED=true
```

Introduzca la clave en el panel, elija operación, trabajadores (1/2/4) y de 1 a
3 repeticiones. Siempre se incluye un baseline secuencial. Se muestran tiempos
crudos, mediana, speedup y eficiencia respecto a los trabajadores configurados.
Un valor menor que 1 de speedup significa que el paralelo fue más lento.

Seguridad y límites:

- Una sola sesión por instancia; pausa obligatoria de 10 segundos entre sesiones.
- Snapshot coherente bajo bloqueo de lectura, limitado a **16 MiB / 64 archivos**.
  Tras copiarlo, el dataset principal vuelve a estar disponible normalmente.
- Cada medición recibe una copia nueva del mismo snapshot, sin índices anteriores.
  Las copias y los temporales propios se eliminan también al fallar.
- Una JVM hija a la vez con **heap máximo de 128 MiB**, opciones de indexación
  controladas y timeout de **60 segundos por ejecución**. Los hijos no heredan
  `JAVA_TOOL_OPTIONS`, `_JAVA_OPTIONS` ni `JDK_JAVA_OPTIONS`.
- Cinco resultados en memoria; se pierden al reiniciar Render.
- Para demostrar recuperación de espacio, PACK permite marcar **uno de cada cinco
  activos como borrado únicamente en el snapshot**. El mismo snapshot modificado
  alimenta todos los motores y repeticiones. Nunca se marcan CDR del dataset principal.

La validación, fuera del intervalo medido, recorre completamente los índices:
comprueba tamaño/conteo, orden de tuplas y cada referencia contra la cabecera
activa. También compara los SHA-256 de los índices entre motores. INDEX debe
conservar los hashes de los datos; PACK debe producir un único `F_1.dat` cuyo hash
coincida con la concatenación de los bytes activos originales. Se informa fallo
si alguna comprobación no coincide.

Los tiempos se toman **dentro del proceso hijo**: incluyen bloqueo, trabajo del
motor, escrituras y publicación; excluyen arranque JVM, copias y verificaciones.
PACK separa sus fases previas a INDEX del tiempo de reindexación. Ambos motores
PACK reconstruyen las tres columnas concurrentemente; no es una comparación
de dos ciclos completamente mono/multihilo. La eficiencia mostrada es
`speedup / trabajadores configurados`, no utilización de CPU.

No hay calentamientos explícitos; el orden de los motores rota por repetición,
pero no se limpia la caché del SO. Render Free comparte CPU: los resultados son
didácticos y no certifican escalabilidad ni rendimiento masivo.

API:

- `GET /api/lab/runs`: disponibilidad, límites e historial/progreso.
- `POST /api/lab/runs`: requiere Bearer y laboratorio habilitado; devuelve
  `202 {"id":"..."}`. Ejemplo de cuerpo:

```json
{"operation":"PACK","repetitions":3,"workers":"1,2,4","injectDeletes":true}
```

`workers` usa texto CSV para conservar el contrato del analizador JSON plano
existente. Parámetros inválidos producen 400; clave incorrecta 403; sesión activa
o pausa entre sesiones 409; laboratorio deshabilitado 503. Un snapshot demasiado
grande o un error de ejecución se informa como sesión `failed`, con sus resultados
parciales y sin declarar equivalencia.

La imagen compila con JDK 17 y ejecuta con JRE 17, como usuario no privilegiado
(UID/GID 10001). No incluye datasets locales ni resultados de benchmarks.

```sh
docker build -t lsdfms .
docker run --rm -p 127.0.0.1:8080:8080 \
  -v lsdfms-data:/app/data lsdfms
```

Abra <http://localhost:8080>. El volumen nombrado conserva los datos al recrear el
contenedor. Para usar un directorio del host, debe ser escribible por UID 10001.
No montar el mismo dataset en varias instancias simultáneas.

Configuración por variables:

| Variable | Por defecto | Descripción |
| --- | --- | --- |
| `PORT` | `8080` | Puerto HTTP; escucha en `0.0.0.0` dentro del contenedor. |
| `DATA_DIR` | `/app/data` | Directorio escribible del dataset y temporales. |
| `INIT_DEMO` | `true` | Copia una muestra sintética de 8 MiB solo si el directorio está vacío (se permite `.gitkeep`). |
| `JAVA_TOOL_OPTIONS` | `-Xmx256m` | Opciones JVM; el consumo total supera el heap y debe medirse. |

Con `INIT_DEMO=false`, proporcionar un dataset válido antes de arrancar.
Nunca se sobrescriben archivos existentes ni se elimina un marcador de
mantenimiento. Si se interrumpe la copia inicial, `.lsdfms-initializing` impide
arrancar con una muestra parcial: revisar/restaurar ese directorio antes de
retirar el marcador. Los argumentos extra del contenedor se pasan a `serve`
(por ejemplo, `--debounce-ms 10000`).

**Render Free — demo desechable, no almacenamiento permanente:**

1. Subir estos archivos a GitHub y crear un **Web Service** desde el repositorio.
2. Seleccionar lenguaje **Docker**, `Dockerfile` en la raíz y cómputo **Free**.
3. Dejar que el entrypoint use el `PORT` asignado por Render; no configurar otro
   comando de arranque. Configurar health check en `/api/status`.
4. Mantener `INIT_DEMO=true` y usar únicamente registros sintéticos.
5. Verificar `/`, búsquedas y mantenimiento después del deploy.

Render Free no admite disco persistente: al dormir, reiniciar o redesplegar se
pierden las modificaciones y se vuelve a copiar la muestra inicial. No sirve para
conservar CDR reales. `/api/status` comprueba disponibilidad HTTP, pero un 200 no
garantiza que el dataset esté listo: revisar también `needsRecover`.

**Seguridad pendiente:** la API todavía no tiene autenticación. Antes de exponerla
a usuarios no confiables, proteger las mutaciones con control de acceso o publicar
una demo de solo lectura. Docker y `referenceVersion` no resuelven ese requisito.

La API usa milisegundos desde la época Unix para el campo `timestamp` de altas, ediciones y
respuestas, y para `lo` y `hi` cuando `col=timestamp`. La consola convierte entre la hora
local del navegador y esos milisegundos. Por ejemplo, `1735689600000` corresponde al
1 de enero de 2025 a las 00:00 UTC. Los registros ya guardados conservan su valor original.

## Generación de datos

### Ordenación externa (sprint 5, en curso)

INDEX y la reindexación de PACK eligen automáticamente una ruta externa cuando el
índice supera el presupuesto de trabajo. Configuración y pendientes en
[docs/sprint-5.md](docs/sprint-5.md).

```sh
java -Xmx512m -Dlsdfms.index.mode=external -Dlsdfms.index.memoryMiB=128 -cp build/classes com.hpc.lsdfms.Main index-parallel data 4
```

El sprint final aún no está cerrado: las pruebas pequeñas no sustituyen la
validación >RAM ni la campaña de escalabilidad.

Dataset para el hito del 50% (**8 archivos, al menos 2 GiB en total**, aproximadamente 20% borrados):

```sh
python3 scripts/generate_cdr.py --output data/2gib --files 8 --total-size 2GiB --deleted-ratio 0.20 --seed 42
java -cp build/classes com.hpc.lsdfms.Main inspect data/2gib
```

Para 10 GiB cambia `--total-size 2GiB` por `--total-size 10GiB`. Reserva espacio
adicional para temporales de `PACK` y archivos de índice.
No se generan datasets masivos automáticamente al compilar o ejecutar pruebas.

Muestra de tamaño exacto en registros:

```sh
python3 scripts/generate_cdr.py --output data/sample --files 2 --records-per-file 1000 --min-payload 64 --max-payload 1024
python3 scripts/generate_cdr.py --help
```

- `--total-size` y `--records-per-file` son excluyentes. Sin ambos se generan 8 MiB.
- El tamaño se distribuye entre archivos; cada archivo termina un registro completo.
  El exceso total es menor que `files × (21 + max-payload)` bytes.
- Unidades decimales `KB/MB/GB` y binarias `KiB/MiB/GiB`; sin unidad se interpretan bytes.
- Payloads entre 64 bytes y 1 MiB, texto UTF-8 con servicio VOZ/SMS/DATA, antena,
  duración, país y metadatos. Los valores por defecto son 128–512 bytes.
- Borrado con probabilidad independiente: 20% es aproximado, no una cuota exacta.
- Números sintéticos peruanos; las claves pueden repetirse. No son datos de clientes reales.
- Misma semilla y configuración producen los mismos archivos en el mismo entorno Python.
- Escritura con buffer de 1 MiB, sin acumular registros en RAM. Memoria independiente
  del tamaño total, salvo la pequeña lista de estadísticas por archivo.
- `manifest.json` registra configuración, formato, conteos y tamaños reales. No forma
  parte de los archivos binarios ni introduce cabeceras de archivo.
- El destino debe estar vacío (se admite `.gitkeep`). No hay `--force`: se protegen
  datasets e índices existentes. Para repetir, usa un directorio nuevo.
- Si falla o se interrumpe la generación, pueden quedar archivos parciales. Sin un
  manifiesto completo no se considera un dataset terminado; no hay reanudación automática.

## Contrato binario

Big-Endian, sin alineación ni cabecera global. Cada registro:

| Offset | Campo | Bytes |
| --- | --- | --- |
| 0 | `isDeleted` (`0` o `1`) | 1 |
| 1 | `recordLength` (longitud **solo** del payload, int32) | 4 |
| 5 | `phoneNumber` (int64) | 8 |
| 13 | `timestamp` (int64, epoch **milisegundos**) | 8 |
| 21 | `payload` (UTF-8) | `recordLength` |

Python: `struct.Struct(">Biqq")`. Java: `CdrFormat`, `FileChannel` y buffer directo reutilizable.
El formato del índice es `long phoneNumber + int fileId + long byteOffset`
(20 bytes); ambos motores lo construyen utilizando la serialización de `IndexEntry`.

`inspect` escanea únicamente archivos `F_<id>.dat` directamente dentro del directorio
indicado (no recursivamente). Valida flags, longitudes y truncamientos, sin leer ni
validar el contenido UTF-8 del payload. `search` verifica las referencias encontradas,
pero no certifica por escaneo completo la integridad de un índice externo.
No se deben modificar archivos durante la inspección.

## Estructura

```text
docs/especificacion-tecnica.md   Objetivos y criterios de aceptación
scripts/generate_cdr.py          Generador streaming reproducible
scripts/benchmark_index.py       Comparativa y verificación del hito del 50%
scripts/benchmark_pack.py        Comparativa PACK → INDEX sin modificar la fuente
src/com/hpc/lsdfms/
  Main.java                     CLI: inspect, search, search-range, serve, index/index-columns/pack/recover y variantes -parallel
  model/                        Contrato CDR y serialización del índice
  io/                           Escaneo, copia acotada, compactación y bloqueo de dataset
  core/                         INDEX/PACK secuenciales/paralelos, índices por columna (un hilo cada uno) y recuperación
  search/                       Búsqueda binaria de rangos con verificación
  server/                       Servidor HTTP sobre ServerSocket, JSON manual, enrutador y API
web/                            Interfaz web (HTML, CSS, JS) servida por el servidor
tests/                          Pruebas sin frameworks externos
data/                           Datasets locales ignorados por Git
build/                          Clases compiladas ignoradas por Git
```

## Estado y siguientes hitos

- [x] Estructura compilable con JDK 17, sin Maven/Gradle ni librerías externas.
- [x] Generador configurable para datasets de 2–10 GiB; validación con muestras pequeñas.
- [x] Inspección Java de archivos generados y pruebas automatizadas del contrato.
- [x] Dataset de al menos 2 GiB generado y validado en el equipo disponible.
- [x] `SequentialEngine`: `INDEX` de referencia.
- [x] `SequentialEngine`: `PACK` de referencia, recuperación e integración con INDEX.
- [x] `ParallelEngine`: `INDEX` concurrente y ordenación sobre primitivos.
- [x] Búsqueda binaria y verificación de `fileId`/`byteOffset`.
- [x] `PACK` paralelo, reemplazo atómico e invalidación/regeneración de índices.
- [ ] Ordenación externa para índices mayores que la RAM y benchmarks de escalabilidad.

El sprint 3 completa los criterios técnicos del **hito del 50%** en este equipo,
con pruebas y mediciones reales. No representa la entrega final: siguen pendientes
ordenación externa y análisis completo de escalabilidad (sprint 5).
