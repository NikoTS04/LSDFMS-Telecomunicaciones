package com.hpc.lsdfms.core;

import com.hpc.lsdfms.io.BinaryFileHandler;
import com.hpc.lsdfms.io.DatasetFiles;
import com.hpc.lsdfms.model.CdrFormat;
import com.hpc.lsdfms.model.ColumnIndex;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.TimeUnit;

/** Experimentos didácticos aislados: una sesión, cinco resultados y un hijo de 128 MiB a la vez. */
public final class Laboratory implements AutoCloseable {
    private static final long MAX_BYTES = 16L * 1024 * 1024;
    private final DatasetService service;
    private final ArrayDeque<Map<String, Object>> history = new ArrayDeque<>();
    private Thread worker;
    private boolean closed;
    private long finishedAt;

    public Laboratory(DatasetService service) {
        this.service = service;
    }

    public synchronized Map<String, Object> snapshot() {
        // Cada entrada se sustituye completa; no se devuelven listas mutables compartidas.
        return Map.of("busy", worker != null, "maxBytes", MAX_BYTES,
                "cooldownMs", Math.max(0, 10_000 - (System.currentTimeMillis() - finishedAt)),
                "history", new ArrayList<>(history));
    }

    public synchronized String start(String operation, int repetitions, List<Integer> workers,
            boolean injectDeletes) {
        if (closed || worker != null || System.currentTimeMillis() - finishedAt < 10_000) {
            throw new IllegalStateException("Laboratorio ocupado o en pausa de 10 segundos entre sesiones");
        }
        if (!List.of("INDEX", "PACK").contains(operation) || repetitions < 1 || repetitions > 3
                || workers.isEmpty() || workers.size() > 3
                || workers.stream().distinct().count() != workers.size()
                || workers.stream().anyMatch(w -> !List.of(1, 2, 4).contains(w))) {
            throw new IllegalArgumentException("Use INDEX o PACK, 1–3 repeticiones y trabajadores únicos 1/2/4");
        }
        String id = UUID.randomUUID().toString();
        Map<String, Object> initial = Map.of("id", id, "operation", operation,
                "status", "running", "stage", "snapshot", "rows", List.of(), "summary", List.of(),
                "repetitions", repetitions, "workers", List.copyOf(workers),
                "at", System.currentTimeMillis());
        history.addFirst(initial);
        while (history.size() > 5) {
            history.removeLast();
        }
        List<Integer> safeWorkers = List.copyOf(workers);
        worker = new Thread(() -> execute(new LinkedHashMap<>(initial), safeWorkers, injectDeletes),
                "lsdfms-laboratory");
        worker.setDaemon(true);
        worker.start();
        return id;
    }

    private synchronized void publish(Map<String, Object> state) {
        history.removeIf(item -> item.get("id").equals(state.get("id")));
        history.addFirst(Map.copyOf(state));
    }

    private void execute(Map<String, Object> state, List<Integer> workers, boolean injectDeletes) {
        Path root = null;
        List<Map<String, Object>> rows = new ArrayList<>();
        try {
            root = Files.createTempDirectory("lsdfms-laboratory-");
            Path source = Files.createDirectory(root.resolve("snapshot"));
            long bytes = service.laboratorySnapshot(source, MAX_BYTES);
            state.put("dataBytes", bytes);
            boolean pack = state.get("operation").equals("PACK");
            state.put("injectedDeletes", pack && injectDeletes ? markDeleted(source) : 0L);
            long active = 0;
            long deleted = 0;
            for (var file : DatasetFiles.list(source)) {
                var stats = BinaryFileHandler.inspect(file.path());
                active += stats.active();
                deleted += stats.deleted();
            }
            state.put("activeRecords", active);
            state.put("deletedRecords", deleted);
            state.put("heapMiB", 128);
            state.put("javaVersion", System.getProperty("java.version"));
            state.put("availableProcessors", Runtime.getRuntime().availableProcessors());
            state.put("os", System.getProperty("os.name") + " " + System.getProperty("os.arch"));
            state.put("indexMode", "auto");
            Map<String, String> sourceHashes = dataHashes(source);
            state.put("sourceHashes", sourceHashes);
            String expectedPacked = pack ? packedHash(source) : "";
            Map<String, String> expectedIndexes = null;
            List<Integer> configurations = new ArrayList<>();
            configurations.add(0);
            configurations.addAll(workers);
            int repetitions = (int) state.get("repetitions");
            state.put("plannedTrials", repetitions * configurations.size());
            publish(state);
            // Alterna el orden por repetición para no asignar siempre la caché caliente al mismo motor.
            for (int repetition = 0; repetition < repetitions; repetition++) {
                List<Integer> order = new ArrayList<>(configurations);
                java.util.Collections.rotate(order, -repetition);
                for (int count : order) {
                    if (Thread.currentThread().isInterrupted()) {
                        throw new InterruptedException("Laboratorio detenido");
                    }
                    Path trial = Files.createDirectory(root.resolve("trial"));
                    try {
                        copyData(source, trial);
                        state.put("stage", (count == 0 ? "sequential" : "parallel-" + count)
                                + " · repetición " + (repetition + 1));
                        publish(state);
                        long[] times = trial(trial, state.get("operation").toString(), count);
                        if (times[3] != active) {
                            throw new IOException("Conteo de activos del motor no coincide");
                        }
                        Map<String, String> indexes = verifyIndexes(trial, pack, active);
                        if (expectedIndexes == null) {
                            expectedIndexes = indexes;
                        } else if (!expectedIndexes.equals(indexes)) {
                            throw new IOException("Los índices secuencial/paralelo difieren");
                        }
                        if (pack) {
                            var files = DatasetFiles.list(trial);
                            if (files.size() != 1 || files.get(0).id() != 1
                                    || !expectedPacked.equals(hash(files.get(0).path()))) {
                                throw new IOException("PACK no conserva exactamente los bytes activos");
                            }
                            long packedBytes = Files.size(files.get(0).path());
                            state.put("packedBytes", packedBytes);
                            state.put("reclaimedBytes", bytes - packedBytes);
                        } else if (!sourceHashes.equals(dataHashes(trial))) {
                            throw new IOException("INDEX modificó los archivos de datos");
                        }
                        rows.add(Map.of("mode", count == 0 ? "sequential" : "parallel",
                                "workers", Math.max(1, count), "repetition", repetition + 1,
                                "elapsedUs", times[0], "packUs", times[1], "indexUs", times[2],
                                "validated", true));
                        state.put("rows", List.copyOf(rows));
                        state.put("summary", summaries(rows));
                        publish(state);
                    } finally {
                        removeOwned(trial);
                    }
                }
            }
            state.put("equivalent", true);
            state.put("indexHashes", expectedIndexes);
            state.put("status", "completed");
        } catch (Exception e) {
            state.put("status", "failed");
            state.put("error", e.getClass().getSimpleName() + ": " + e.getMessage());
            if (e instanceof InterruptedException) {
                Thread.currentThread().interrupt();
            }
        } finally {
            if (root != null) {
                try {
                    removeOwned(root);
                } catch (IOException e) {
                    state.put("cleanupError", "No se pudieron eliminar todos los temporales del laboratorio");
                    state.put("status", "failed");
                }
            }
            state.put("stage", "finished");
            publish(state);
            synchronized (this) {
                finishedAt = System.currentTimeMillis();
                worker = null;
            }
        }
    }

    private static long[] trial(Path directory, String operation, int workers)
            throws IOException, InterruptedException {
        Path log = directory.resolve("trial.log");
        ProcessBuilder builder = new ProcessBuilder(Path.of(System.getProperty("java.home"), "bin", "java").toString(),
                "-Xmx128m", "-Dlsdfms.index.mode=auto", "-cp", System.getProperty("java.class.path"),
                LaboratoryTrial.class.getName(), operation, Integer.toString(workers), directory.toString())
                .redirectErrorStream(true).redirectOutput(log.toFile());
        // No heredar opciones que cambien el heap o inyecten agentes en los experimentos.
        for (String name : List.of("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS")) {
            builder.environment().remove(name);
        }
        Process child = builder.start();
        try {
            if (!child.waitFor(60, TimeUnit.SECONDS)) {
                throw new IOException("Una ejecución excedió el límite de 60 segundos");
            }
            if (child.exitValue() != 0) {
                throw new IOException("Falló el motor hijo (exit " + child.exitValue() + ")");
            }
            String line = Files.readAllLines(log).stream().filter(s -> s.startsWith("RESULT\t"))
                    .findFirst().orElseThrow(() -> new IOException("Falta resultado del motor"));
            String[] parts = line.split("\t");
            return new long[] {Long.parseLong(parts[1]), Long.parseLong(parts[2]),
                    Long.parseLong(parts[3]), Long.parseLong(parts[4])};
        } finally {
            if (child.isAlive()) {
                child.destroyForcibly();
                child.waitFor();
            }
        }
    }

    private static List<Map<String, Object>> summaries(List<Map<String, Object>> rows) {
        List<Map<String, Object>> out = new ArrayList<>();
        long baseline = median(rows.stream().filter(r -> r.get("mode").equals("sequential")).toList());
        for (String mode : List.of("sequential", "parallel")) {
            for (int workers : List.of(1, 2, 4)) {
                var group = rows.stream().filter(r -> r.get("mode").equals(mode)
                        && r.get("workers").equals(workers)).toList();
                if (!group.isEmpty()) {
                    long middle = median(group);
                    out.add(Map.of("mode", mode, "workers", workers, "samples", group.size(),
                            "medianUs", middle, "speedupMilli", middle > 0 ? baseline * 1000 / middle : 0,
                            "efficiencyMilli", middle > 0 ? baseline * 1000 / middle / workers : 0));
                }
            }
        }
        return out;
    }

    private static long median(List<Map<String, Object>> rows) {
        long[] values = rows.stream().mapToLong(r -> (long) r.get("elapsedUs")).sorted().toArray();
        if (values.length == 0) {
            return 0;
        }
        return values.length % 2 == 1 ? values[values.length / 2]
                : (values[values.length / 2 - 1] + values[values.length / 2]) / 2;
    }

    private static void copyData(Path source, Path target) throws IOException {
        for (var file : DatasetFiles.list(source)) {
            Files.copy(file.path(), target.resolve(file.path().getFileName()));
        }
    }

    private static long markDeleted(Path directory) throws IOException {
        long seen = 0;
        long changed = 0;
        for (var file : DatasetFiles.list(directory)) {
            try (FileChannel channel = FileChannel.open(file.path(), StandardOpenOption.READ,
                    StandardOpenOption.WRITE)) {
                for (long offset = 0; offset < channel.size();) {
                    var header = BinaryFileHandler.readHeader(channel, file.path(), offset);
                    if (!header.deleted() && seen++ % 5 == 0) {
                        channel.position(offset);
                        channel.write(ByteBuffer.wrap(new byte[] {1}));
                        changed++;
                    }
                    offset += CdrFormat.HEADER_BYTES + header.payloadLength();
                }
            }
        }
        return changed;
    }

    private static Map<String, String> dataHashes(Path directory) throws IOException {
        Map<String, String> hashes = new LinkedHashMap<>();
        for (var file : DatasetFiles.list(directory)) {
            hashes.put(file.path().getFileName().toString(), hash(file.path()));
        }
        return hashes;
    }

    private static MessageDigest digest() {
        try {
            return MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private static String hash(Path path) throws IOException {
        MessageDigest digest = digest();
        try (var input = Files.newInputStream(path)) {
            byte[] buffer = new byte[65536];
            for (int n; (n = input.read(buffer)) != -1;) {
                digest.update(buffer, 0, n);
            }
        }
        return HexFormat.of().formatHex(digest.digest());
    }

    private static String packedHash(Path directory) throws IOException {
        MessageDigest digest = digest();
        ByteBuffer buffer = ByteBuffer.allocate(65536);
        for (var file : DatasetFiles.list(directory)) {
            try (FileChannel channel = FileChannel.open(file.path(), StandardOpenOption.READ)) {
                for (long offset = 0; offset < channel.size();) {
                    var header = BinaryFileHandler.readHeader(channel, file.path(), offset);
                    long length = CdrFormat.HEADER_BYTES + (long) header.payloadLength();
                    if (!header.deleted()) {
                        channel.position(offset);
                        for (long left = length; left > 0;) {
                            buffer.clear().limit((int) Math.min(left, buffer.capacity()));
                            int n = channel.read(buffer);
                            if (n <= 0) {
                                throw new IOException("Lectura incompleta del oráculo PACK");
                            }
                            digest.update(buffer.array(), 0, n);
                            left -= n;
                        }
                    }
                    offset += length;
                }
            }
        }
        return HexFormat.of().formatHex(digest.digest());
    }

    private static Map<String, String> verifyIndexes(Path directory, boolean pack, long active)
            throws IOException {
        Map<String, String> hashes = new LinkedHashMap<>();
        for (ColumnIndex column : pack ? ColumnIndex.values() : new ColumnIndex[] {ColumnIndex.PHONE}) {
            Path index = directory.resolve(column.fileName());
            if (Files.size(index) != active * 20) {
                throw new IOException("Tamaño de índice incorrecto");
            }
            ByteBuffer entry = ByteBuffer.allocate(20).order(CdrFormat.BYTE_ORDER);
            long previousKey = Long.MIN_VALUE;
            int previousFile = 0;
            long previousOffset = -1;
            Map<Integer, FileChannel> files = new LinkedHashMap<>();
            try (FileChannel channel = FileChannel.open(index, StandardOpenOption.READ)) {
                while (channel.position() < channel.size()) {
                    entry.clear();
                    while (entry.hasRemaining()) {
                        if (channel.read(entry) < 0) {
                            throw new IOException("Índice truncado");
                        }
                    }
                    entry.flip();
                    long key = entry.getLong();
                    int file = entry.getInt();
                    long offset = entry.getLong();
                    if (key < previousKey || (key == previousKey && (file < previousFile
                            || (file == previousFile && offset <= previousOffset)))) {
                        throw new IOException("Índice desordenado o referencia duplicada");
                    }
                    Path path = directory.resolve("F_" + file + ".dat");
                    if (!files.containsKey(file)) {
                        files.put(file, FileChannel.open(path, StandardOpenOption.READ));
                    }
                    var header = BinaryFileHandler.readHeader(files.get(file), path, offset);
                    long actual = switch (column) {
                        case PHONE -> header.phoneNumber();
                        case TIMESTAMP -> header.timestamp();
                        case SIZE -> header.payloadLength();
                    };
                    if (header.deleted() || key != actual) {
                        throw new IOException("Referencia de índice inválida");
                    }
                    previousKey = key;
                    previousFile = file;
                    previousOffset = offset;
                }
            } finally {
                for (var channel : files.values()) {
                    channel.close();
                }
            }
            hashes.put(column.columnName(), hash(index));
        }
        return hashes;
    }

    private static void removeOwned(Path directory) throws IOException {
        if (!Files.exists(directory)) {
            return;
        }
        try (var paths = Files.walk(directory)) {
            for (Path path : paths.sorted(Comparator.reverseOrder()).toList()) {
                Files.delete(path);
            }
        }
    }

    @Override
    public void close() {
        Thread running;
        synchronized (this) {
            closed = true;
            running = worker;
        }
        if (running != null) {
            running.interrupt();
            try {
                running.join(10_000);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }
    }
}
