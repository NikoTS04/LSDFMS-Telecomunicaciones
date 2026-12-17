package com.hpc.lsdfms.core;

import com.hpc.lsdfms.io.BinaryFileHandler;
import com.hpc.lsdfms.io.DatasetAccess;
import com.hpc.lsdfms.io.DatasetFiles;
import com.hpc.lsdfms.io.RecordRanges;
import com.hpc.lsdfms.model.ColumnIndex;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.stream.Stream;

/**
 * Protocolo único de PACK, independiente del modo de ejecución de las tareas.
 *
 * <p>El dataset se divide en rangos alineados a registros, cada rango se compacta en su propio
 * temporal (en paralelo), los temporales se concatenan en orden en un único archivo y este
 * reemplaza al dataset como {@code F_1.dat}. El marcador de mantenimiento tiene dos fases:
 * antes del COMMIT nada visible cambió, así que recuperar descarta los temporales y rehace PACK;
 * después del COMMIT el archivo unificado está completo y verificado, así que recuperar solo
 * termina el intercambio (borrar los demás {@code F_<id>.dat} y mover el unificado).
 */
final class PackMaintenance {
    static final String PART_PREFIX = ".lsdfms-pack-part-";
    static final String MERGED_NAME = ".lsdfms-pack-merged.tmp";
    static final String RESULT_NAME = "F_1.dat";

    @FunctionalInterface
    interface Runner {
        void run(List<Callable<Void>> tasks) throws IOException;
    }

    @FunctionalInterface
    interface Indexer {
        long index(Path directory, List<DatasetFiles.Source> sources) throws IOException;
    }

    private PackMaintenance() { }

    static SequentialEngine.PackStats execute(DatasetAccess access, boolean recovery,
            int partitions, SequentialEngine.Operations operations, Runner runner,
            Indexer indexer) throws IOException {
        return execute(access, recovery, partitions, operations, runner, indexer, ProcessObserver.NONE);
    }

    static SequentialEngine.PackStats execute(DatasetAccess access, boolean recovery,
            int partitions, SequentialEngine.Operations operations, Runner runner,
            Indexer indexer, ProcessObserver observer) throws IOException {
        observer.phase(recovery ? "recover" : "inspect", "pack");
        if (recovery) {
            access.requireRecovery();
        } else {
            access.requireReady();
        }
        Path directory = access.directory();
        if (recovery && access.isCommitted()) {
            // Recovery after COMMIT is one observed stage; never claim the skipped phases ran.
            var resumed = resumeAfterCommit(access, operations, indexer);
            if (resumed != null) {
                return resumed;
            }
            // Se rehace PACK desde cero: el marcador vuelve a la fase inicial para que un fallo
            // durante el rehecho nunca promueva un unificado incompleto.
            access.restartMaintenance();
        }
        if (recovery) {
            // Solo lo que PACK nombra y posee; los .tmp ajenos o de nombres antiguos no se tocan.
            deleteOwnTemporaries(directory, true);
        }
        List<DatasetFiles.Source> sources = DatasetFiles.list(directory);
        List<RecordRanges.Range> ranges = RecordRanges.partition(sources, partitions);
        long[] bytes = new long[ranges.size()];
        long[] actives = new long[ranges.size()];
        List<Callable<Void>> tasks = new ArrayList<>();
        for (int i = 0; i < ranges.size(); i++) {
            int part = i;
            var range = ranges.get(i);
            tasks.add(() -> {
                var stat = BinaryFileHandler.inspect(range.path(), range.start(), range.end());
                bytes[part] = stat.bytes();
                actives[part] = stat.active();
                return null;
            });
        }
        runner.run(tasks);
        long before = 0;
        long active = 0;
        for (int i = 0; i < bytes.length; i++) {
            before += bytes[i];
            active += actives[i];
        }
        IndexTuples.checkInterrupted();
        if (!recovery) {
            access.beginMaintenance();
        }
        // Los offsets cambian: se invalidan los índices de todas las columnas, no solo el de teléfono.
        for (ColumnIndex column : ColumnIndex.values()) {
            Path index = directory.resolve(column.fileName());
            if (Files.exists(index, LinkOption.NOFOLLOW_LINKS)
                    && !Files.isRegularFile(index, LinkOption.NOFOLLOW_LINKS)) {
                throw new IOException("Destino de índice no regular: " + index);
            }
            Files.deleteIfExists(index);
        }
        Path merged = directory.resolve(MERGED_NAME);
        Path[] partials = new Path[ranges.size()];
        long[] sizes = new long[ranges.size()];
        boolean committed = false;
        try {
            observer.phase("compact", "pack");
            tasks.clear();
            for (int i = 0; i < ranges.size(); i++) {
                int part = i;
                var range = ranges.get(i);
                tasks.add(() -> {
                    IndexTuples.checkInterrupted();
                    Path temporary = Files.createTempFile(directory, PART_PREFIX + part + "-", ".tmp");
                    partials[part] = temporary;
                    boolean done = false;
                    try {
                        operations.compact(range, temporary);
                        IndexTuples.checkInterrupted();
                        sizes[part] = Files.size(temporary);
                        done = true;
                    } finally {
                        if (!done) {
                            Files.deleteIfExists(temporary);
                        }
                    }
                    return null;
                });
            }
            runner.run(tasks);
            IndexTuples.checkInterrupted();
            long total = 0;
            for (long size : sizes) {
                total += size;
            }
            Files.deleteIfExists(merged);
            observer.phase("merge", "pack");
            operations.merge(List.of(partials), merged);
            observer.phase("verify", "pack");
            var check = BinaryFileHandler.inspect(merged);
            if (check.deleted() != 0 || check.records() != active || check.bytes() != total) {
                throw new IOException("Validación del archivo unificado de PACK fallida: " + merged);
            }
            // El unificado ya es completo y verificado: los parciales sobran antes del COMMIT.
            for (Path partial : partials) {
                Files.deleteIfExists(partial);
            }
            IndexTuples.checkInterrupted();
            try {
                observer.phase("commit", "pack");
                operations.commit(access);
                committed = true;
            } catch (IOException | RuntimeException | Error e) {
                committed = access.isCommitted();
                throw e;
            }
        } finally {
            if (!committed) {
                for (Path partial : partials) {
                    if (partial != null) {
                        Files.deleteIfExists(partial);
                    }
                }
                Files.deleteIfExists(merged);
            }
        }
        observer.phase("swap", "pack");
        long after = swap(access, operations);
        observer.phase("completed", "pack");
        IndexTuples.checkInterrupted();
        long indexed = indexer.index(directory, DatasetFiles.list(directory));
        if (indexed != active) {
            throw new IOException("Conteo de activos cambió durante PACK");
        }
        IndexTuples.checkInterrupted();
        access.finishMaintenance();
        return new SequentialEngine.PackStats(before, after, active);
    }

    /**
     * Marcador en COMMIT: termina el intercambio y reindexa. Devuelve {@code null} solo si el
     * unificado ya no existe y aún hay archivos originales (el COMMIT se escribió pero el
     * temporal se descartó antes del intercambio): en ese caso los originales están intactos y
     * se rehace PACK completo.
     */
    private static SequentialEngine.PackStats resumeAfterCommit(DatasetAccess access,
            SequentialEngine.Operations operations, Indexer indexer) throws IOException {
        Path directory = access.directory();
        Path merged = directory.resolve(MERGED_NAME);
        boolean pending = Files.isRegularFile(merged, LinkOption.NOFOLLOW_LINKS);
        if (!pending && DatasetFiles.find(directory).stream().anyMatch(s -> s.id() != 1)) {
            return null;
        }
        long after = swap(access, operations);
        deleteOwnTemporaries(directory, false);
        IndexTuples.checkInterrupted();
        long indexed = indexer.index(directory, DatasetFiles.list(directory));
        IndexTuples.checkInterrupted();
        access.finishMaintenance();
        return new SequentialEngine.PackStats(after, after, indexed);
    }

    /** Fase posterior al COMMIT; idempotente: puede reanudarse tras cualquier interrupción. */
    private static long swap(DatasetAccess access, SequentialEngine.Operations operations)
            throws IOException {
        Path directory = access.directory();
        Path merged = directory.resolve(MERGED_NAME);
        Path result = directory.resolve(RESULT_NAME);
        if (Files.isRegularFile(merged, LinkOption.NOFOLLOW_LINKS)) {
            for (var source : DatasetFiles.find(directory)) {
                if (source.id() != 1) {
                    operations.discard(source.path());
                }
            }
            // Los borrados deben ser durables antes del renombrado: si el renombrado llegara a disco
            // primero, un corte de energía dejaría F_1 unificado junto a los originales.
            access.syncDirectory();
            operations.replace(merged, result);
            access.syncDirectory();
        }
        if (!Files.isRegularFile(result, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Falta " + RESULT_NAME + " tras el COMMIT de PACK: " + directory);
        }
        return Files.size(result);
    }

    private static void deleteOwnTemporaries(Path directory, boolean includeMerged)
            throws IOException {
        try (Stream<Path> paths = Files.list(directory)) {
            for (Path path : paths.toList()) {
                String name = path.getFileName().toString();
                boolean own = (name.startsWith(PART_PREFIX) && name.endsWith(".tmp"))
                        || name.equals(DatasetAccess.MAINTENANCE_COMMIT_TEMP)
                        || (includeMerged && name.equals(MERGED_NAME));
                if (own && Files.isRegularFile(path, LinkOption.NOFOLLOW_LINKS)) {
                    Files.delete(path);
                }
            }
        }
    }

    static void sequential(List<Callable<Void>> tasks) throws IOException {
        for (var task : tasks) {
            try {
                task.call();
            } catch (IOException e) {
                throw e;
            } catch (Exception e) {
                throw new IOException("Falló una tarea de PACK", e);
            }
        }
    }
}
