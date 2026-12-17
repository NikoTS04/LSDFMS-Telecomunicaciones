package com.hpc.lsdfms.core;

import com.hpc.lsdfms.io.BinaryFileHandler;
import com.hpc.lsdfms.io.DatasetAccess;
import com.hpc.lsdfms.io.DatasetFiles;
import com.hpc.lsdfms.io.RecordRanges;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorCompletionService;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/** INDEX/PACK por rangos de registros con un pool acotado y mantenimiento bajo exclusión. */
public final class ParallelEngine {
    public static final int MAX_WORKERS = 256;
    private final int workers;
    private final Scanner scanner;
    private final SequentialEngine.Operations operations;
    private final ProcessObserver observer;

    interface Scanner {
        default long count(Path path) throws IOException {
            return BinaryFileHandler.inspect(path).active();
        }

        default void scan(Path path, BinaryFileHandler.ActiveRecordConsumer consumer)
                throws IOException {
            BinaryFileHandler.scan(path, consumer);
        }

        /** Cuenta activos de un rango; un rango que cubre el archivo usa {@link #count(Path)}. */
        default long count(RecordRanges.Range range) throws IOException {
            return range.whole() ? count(range.path())
                    : BinaryFileHandler.inspect(range.path(), range.start(), range.end()).active();
        }

        /** Escanea un rango; un rango que cubre el archivo usa {@link #scan(Path, ActiveRecordConsumer)}. */
        default void scan(RecordRanges.Range range, BinaryFileHandler.ActiveRecordConsumer consumer)
                throws IOException {
            if (range.whole()) {
                scan(range.path(), consumer);
            } else {
                BinaryFileHandler.scan(range.path(), range.start(), range.end(), consumer);
            }
        }
    }

    public ParallelEngine(int workers) {
        this(workers, new Scanner() { });
    }

    ParallelEngine(int workers, Scanner scanner) {
        this(workers, scanner, new SequentialEngine.Operations() { });
    }

    ParallelEngine(int workers, SequentialEngine.Operations operations) {
        this(workers, new Scanner() { }, operations);
    }

    ParallelEngine(int workers, Scanner scanner, SequentialEngine.Operations operations) {
        this(workers, scanner, operations, ProcessObserver.NONE);
    }

    ParallelEngine(int workers, Scanner scanner, SequentialEngine.Operations operations,
            ProcessObserver observer) {
        if (workers < 1 || workers > MAX_WORKERS) {
            throw new IllegalArgumentException("Trabajadores deben estar entre 1 y " + MAX_WORKERS);
        }
        this.workers = workers;
        this.scanner = scanner;
        this.operations = operations;
        this.observer = observer;
    }

    public long index(Path directory) throws IOException {
        try (DatasetAccess access = DatasetAccess.acquire(directory)) {
            access.requireReady();
            Path root = access.directory();
            var ranges = RecordRanges.partition(DatasetFiles.list(root), workers);
            int parallelism = Math.max(1, Math.min(workers, ranges.size()));
            ExecutorService executor = executor(parallelism, "index");
            try {
                return indexLocked(root, ranges, executor, parallelism);
            } finally {
                stopAndJoin(executor);
            }
        }
    }

    public SequentialEngine.PackStats pack(Path directory) throws IOException {
        return maintain(directory, false);
    }

    public SequentialEngine.PackStats recover(Path directory) throws IOException {
        return maintain(directory, true);
    }

    private SequentialEngine.PackStats maintain(Path directory, boolean recovery) throws IOException {
        try (DatasetAccess access = DatasetAccess.acquire(directory)) {
            ExecutorService executor = executor(workers, "pack");
            try {
                return PackMaintenance.execute(access, recovery, workers, operations,
                        tasks -> run(executor, tasks),
                        (root, files) -> new ColumnIndexBuilder(scanner, operations)
                                .withObserver(observer).buildLocked(root, files), observer);
            } finally {
                stopAndJoin(executor);
            }
        }
    }

    private static ExecutorService executor(int parallelism, String operation) {
        AtomicInteger threadId = new AtomicInteger();
        return Executors.newFixedThreadPool(parallelism, task ->
                new Thread(task, "lsdfms-" + operation + "-" + threadId.incrementAndGet()));
    }

    /** El llamador mantiene el mismo bloqueo y pool durante PACK e INDEX. */
    private long indexLocked(Path root, List<RecordRanges.Range> ranges,
            ExecutorService executor, int parallelism) throws IOException {
        long[] counts = new long[ranges.size()];
        List<Callable<Void>> tasks = new ArrayList<>();
        for (int i = 0; i < ranges.size(); i++) {
            int part = i;
            tasks.add(() -> {
                counts[part] = scanner.count(ranges.get(part));
                return null;
            });
        }
        run(executor, tasks);
        long count = 0;
        for (long amount : counts) {
            count = Math.addExact(count, amount);
        }
        if (ExternalIndex.required(count, 2)) {
            return ExternalIndex.build(root, ranges, count, parallelism, scanner, jobs -> {
                try {
                    run(executor, jobs);
                } catch (IOException | RuntimeException | Error e) {
                    stopAndJoin(executor);
                    throw e;
                }
            }, operations::replace);
        }
        IndexTuples tuples = IndexTuples.allocate(count, 2);
        tasks.clear();
        int start = 0;
        for (int i = 0; i < ranges.size(); i++) {
            var range = ranges.get(i);
            int from = start;
            int to = from + (int) counts[i];
            start = to;
            tasks.add(() -> {
                int[] position = {from};
                scanner.scan(range, (phone, offset) -> {
                    if (position[0] >= to) {
                        throw new IOException("El dataset creció durante INDEX");
                    }
                    tuples.put(position[0]++, phone, range.fileId(), offset);
                });
                if (position[0] != to) {
                    throw new IOException("El dataset cambió durante INDEX");
                }
                return null;
            });
        }
        run(executor, tasks);
        IndexTuples sorted = sort(executor, tuples, parallelism);
        IndexWriter.publish(root, sorted, operations::replace);
        return count;
    }

    private static IndexTuples sort(ExecutorService executor, IndexTuples tuples, int workers)
            throws IOException {
        if (tuples.size == 0) {
            return tuples;
        }
        int runs = Math.min(workers, tuples.size);
        int[] boundaries = new int[runs + 1];
        List<Callable<Void>> tasks = new ArrayList<>();
        for (int i = 0; i <= runs; i++) {
            boundaries[i] = (int) ((long) tuples.size * i / runs);
        }
        for (int i = 0; i < runs; i++) {
            int from = boundaries[i];
            int to = boundaries[i + 1];
            tasks.add(() -> {
                tuples.sort(from, to);
                return null;
            });
        }
        run(executor, tasks);
        if (runs == 1) {
            return tuples;
        }
        IndexTuples current = tuples;
        IndexTuples other = new IndexTuples(tuples.size);
        for (int width = 1; width < runs; width *= 2) {
            tasks.clear();
            IndexTuples source = current;
            IndexTuples target = other;
            for (int i = 0; i < runs; i += 2 * width) {
                int from = boundaries[i];
                int middle = boundaries[Math.min(i + width, runs)];
                int to = boundaries[Math.min(i + 2 * width, runs)];
                tasks.add(() -> {
                    source.merge(from, middle, to, target);
                    return null;
                });
            }
            run(executor, tasks);
            current = target;
            other = source;
        }
        return current;
    }

    /** Observa fallos en orden de finalización, no de envío. */
    private static void run(ExecutorService executor, List<Callable<Void>> tasks)
            throws IOException {
        var completion = new ExecutorCompletionService<Void>(executor);
        List<Future<Void>> futures = new ArrayList<>();
        try {
            for (var task : tasks) {
                futures.add(completion.submit(task));
            }
            for (int i = 0; i < tasks.size(); i++) {
                completion.take().get();
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new InterruptedIOException("Operación paralela interrumpida");
        } catch (ExecutionException e) {
            if (e.getCause() instanceof IOException io) {
                throw io;
            }
            if (e.getCause() instanceof Error error) {
                throw error;
            }
            throw new IOException("Falló un trabajador paralelo", e.getCause());
        } finally {
            for (var future : futures) {
                future.cancel(true);
            }
        }
    }

    /** No libera el dataset mientras sobreviva una tarea de esta operación. */
    private static void stopAndJoin(ExecutorService executor) {
        boolean interrupted = Thread.interrupted();
        executor.shutdownNow();
        try {
            while (true) {
                try {
                    if (executor.awaitTermination(1, TimeUnit.SECONDS)) {
                        break;
                    }
                } catch (InterruptedException e) {
                    interrupted = true;
                }
            }
        } finally {
            if (interrupted) {
                Thread.currentThread().interrupt();
            }
        }
    }
}
