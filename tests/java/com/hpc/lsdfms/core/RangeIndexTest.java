package com.hpc.lsdfms.core;

import com.hpc.lsdfms.io.RecordRanges;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Random;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/** INDEX paralelo sobre rangos: mismos bytes que el secuencial y más de una tarea con un archivo. */
public final class RangeIndexTest {
    private RangeIndexTest() { }

    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]);
        for (String mode : new String[]{"memory", "external"}) {
            System.setProperty("lsdfms.index.mode", mode);
            System.setProperty("lsdfms.index.chunkEntries", "64");
            for (int files : new int[]{1, 3}) {
                Path directory = Files.createDirectory(root.resolve(mode + "-" + files));
                Random random = new Random(11 + files);
                for (int id = 1; id <= files; id++) {
                    Files.write(directory.resolve("F_" + id + ".dat"), records(random, 400 / files));
                }
                long expected = new SequentialEngine().index(directory);
                byte[] baseline = Files.readAllBytes(directory.resolve(SequentialEngine.INDEX_NAME));
                for (int workers : new int[]{1, 2, 3, 4, 8, 64}) {
                    Files.delete(directory.resolve(SequentialEngine.INDEX_NAME));
                    Set<String> seen = ConcurrentHashMap.newKeySet();
                    ParallelEngine.Scanner scanner = new ParallelEngine.Scanner() {
                        @Override
                        public long count(RecordRanges.Range range) throws IOException {
                            seen.add(range.fileId() + "@" + range.start());
                            return ParallelEngine.Scanner.super.count(range);
                        }
                    };
                    long count = new ParallelEngine(workers, scanner).index(directory);
                    check(count == expected, "Conteo igual al secuencial");
                    check(Arrays.equals(baseline,
                            Files.readAllBytes(directory.resolve(SequentialEngine.INDEX_NAME))),
                            "Bytes idénticos: " + mode + " files=" + files + " workers=" + workers);
                    int minimum = workers == 1 ? 1 : Math.max(2, Math.min(files, workers));
                    check(seen.size() >= minimum, "Tareas por rango: " + seen.size() + " con W="
                            + workers + " files=" + files);
                    if (files == 1 && workers > 1) {
                        check(seen.size() > 1, "Un solo archivo debe producir más de una tarea");
                    }
                }
            }
        }
    }

    private static byte[] records(Random random, int count) {
        ByteBuffer buffer = ByteBuffer.allocate(count * (21 + 40));
        for (int i = 0; i < count; i++) {
            int length = random.nextInt(40);
            buffer.put((byte) (random.nextInt(4) == 0 ? 1 : 0)).putInt(length)
                    .putLong(random.nextInt(30)).putLong(i).put(new byte[length]);
        }
        return Arrays.copyOf(buffer.array(), buffer.position());
    }

    private static void check(boolean condition, String message) {
        if (!condition) {
            throw new AssertionError(message);
        }
    }
}
