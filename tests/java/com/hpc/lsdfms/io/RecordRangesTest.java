package com.hpc.lsdfms.io;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;
import java.util.TreeSet;

/** Particiones alineadas a registros: cobertura exacta, determinismo y validación de cabeceras. */
public final class RecordRangesTest {
    private RecordRangesTest() { }

    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]);
        Random random = new Random(7);

        // Un solo archivo con payloads de tamaños muy distintos.
        Path single = Files.createDirectory(root.resolve("single"));
        TreeSet<Long> boundaries = write(single.resolve("F_1.dat"), 500, random, 300);
        var one = sources(single);
        for (int parts : new int[]{1, 2, 3, 4, 7, 64, 1000}) {
            var ranges = RecordRanges.partition(one, parts);
            checkCover(ranges, one, boundaries);
            check(ranges.size() <= parts, "A lo sumo N rangos: " + parts);
            if (parts > 1) {
                check(ranges.size() > 1, "Un archivo grande se divide con N=" + parts);
            }
            check(ranges.equals(RecordRanges.partition(one, parts)), "Determinista");
            if (parts <= 7) {
                long fair = Files.size(one.get(0).path()) / parts;
                for (var range : ranges) {
                    check(range.bytes() <= fair + 2 * 321L, "Balanceo por bytes: " + range);
                }
            }
        }
        check(RecordRanges.partition(one, 1).get(0).whole(), "Un rango entero se marca whole");
        check(!RecordRanges.partition(one, 3).get(0).whole(), "Un sub-rango no es whole");

        // Más trabajadores que registros: nunca más rangos que registros, sin rangos vacíos.
        Path tiny = Files.createDirectory(root.resolve("tiny"));
        TreeSet<Long> tinyBoundaries = write(tiny.resolve("F_2.dat"), 3, random, 10);
        var tinyRanges = RecordRanges.partition(sources(tiny), 16);
        checkCover(tinyRanges, sources(tiny), tinyBoundaries);
        check(tinyRanges.size() <= 3, "N mayor que los registros");

        // Un único registro enorme no puede partirse.
        Path huge = Files.createDirectory(root.resolve("huge"));
        write(huge.resolve("F_1.dat"), 1, random, 5000);
        check(RecordRanges.partition(sources(huge), 8).size() == 1, "Un registro no se corta");

        // Muchos archivos pequeños: uno por archivo cuando hay al menos N; vacíos omitidos.
        Path many = Files.createDirectory(root.resolve("many"));
        for (int id : new int[]{1, 2, 3, 5, 9, 12, 20}) {
            write(many.resolve("F_" + id + ".dat"), id == 3 ? 0 : 20, random, 40);
        }
        var manySources = sources(many);
        var perFile = RecordRanges.partition(manySources, 2);
        check(perFile.size() == 6, "Un rango por archivo no vacío");
        check(perFile.stream().allMatch(RecordRanges.Range::whole), "Rangos enteros");
        check(perFile.stream().noneMatch(r -> r.fileId() == 3), "Archivo vacío sin rangos");
        for (int i = 1; i < perFile.size(); i++) {
            check(perFile.get(i - 1).fileId() < perFile.get(i).fileId(), "Orden por fileId");
        }
        // Menos archivos que N: se reparten cortes extra entre los archivos, ordenados.
        var spread = RecordRanges.partition(manySources, 12);
        check(spread.size() > 6 && spread.size() <= 12, "Cortes extra repartidos");
        for (int i = 1; i < spread.size(); i++) {
            var a = spread.get(i - 1);
            var b = spread.get(i);
            check(a.fileId() < b.fileId() || (a.fileId() == b.fileId() && a.end() == b.start()),
                    "Orden (fileId, offset) sin huecos ni solapes");
        }

        // Todo vacío: sin rangos.
        Path empty = Files.createDirectory(root.resolve("empty"));
        Files.write(empty.resolve("F_1.dat"), new byte[0]);
        Files.write(empty.resolve("F_4.dat"), new byte[0]);
        check(RecordRanges.partition(sources(empty), 4).isEmpty(), "Dataset vacío");

        // Cabeceras inválidas durante el recorrido de cortes.
        Path bad = Files.createDirectory(root.resolve("bad"));
        byte[] flag = record(0, 1, 4);
        flag[0] = 2;
        Files.write(bad.resolve("F_1.dat"), concat(record(0, 1, 4), record(0, 2, 4), flag));
        expectFailure(() -> RecordRanges.partition(sources(bad), 3), "isDeleted");
        Files.write(bad.resolve("F_1.dat"), concat(record(0, 1, 4), record(0, 2, 4),
                java.util.Arrays.copyOf(record(0, 3, 50), 30)));
        expectFailure(() -> RecordRanges.partition(sources(bad), 3), "payload");
        Files.write(bad.resolve("F_1.dat"), concat(record(0, 1, 4), record(0, 2, 4), new byte[5]));
        expectFailure(() -> RecordRanges.partition(sources(bad), 3), "cabecera truncada");

        // Un escaneo por rango reproduce exactamente el escaneo completo.
        List<long[]> full = new ArrayList<>();
        BinaryFileHandler.scan(one.get(0).path(), (phone, offset) -> full.add(new long[]{phone, offset}));
        List<long[]> parts = new ArrayList<>();
        for (var range : RecordRanges.partition(one, 5)) {
            BinaryFileHandler.scan(range.path(), range.start(), range.end(),
                    (phone, offset) -> parts.add(new long[]{phone, offset}));
        }
        check(full.size() == parts.size(), "Mismo número de activos");
        for (int i = 0; i < full.size(); i++) {
            check(full.get(i)[0] == parts.get(i)[0] && full.get(i)[1] == parts.get(i)[1],
                    "Mismos activos en el mismo orden");
        }
        expectFailure(() -> BinaryFileHandler.inspect(one.get(0).path(), 1, 30), "payload");
    }

    private static void checkCover(List<RecordRanges.Range> ranges, List<DatasetFiles.Source> sources,
            TreeSet<Long> boundaries) throws IOException {
        long expectedStart = 0;
        long covered = 0;
        for (var range : ranges) {
            check(range.start() == expectedStart, "Contiguos desde 0: " + range);
            check(range.end() > range.start(), "Sin rangos vacíos: " + range);
            check(boundaries.contains(range.start()) && boundaries.contains(range.end()),
                    "Extremos en frontera de registro: " + range);
            expectedStart = range.end();
            covered += range.bytes();
        }
        check(covered == Files.size(sources.get(0).path()) && expectedStart == covered,
                "Cubre cada byte exactamente una vez");
    }

    private static List<DatasetFiles.Source> sources(Path directory) throws IOException {
        return DatasetFiles.list(directory);
    }

    /** Devuelve las fronteras de registro (incluye 0 y el tamaño final). */
    private static TreeSet<Long> write(Path file, int records, Random random, int maxPayload)
            throws IOException {
        TreeSet<Long> boundaries = new TreeSet<>();
        long offset = 0;
        boundaries.add(0L);
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
        for (int i = 0; i < records; i++) {
            int length = random.nextInt(maxPayload + 1);
            byte[] record = record(random.nextInt(5) == 0 ? 1 : 0, random.nextInt(20), length);
            out.write(record);
            offset += record.length;
            boundaries.add(offset);
        }
        Files.write(file, out.toByteArray());
        return boundaries;
    }

    private static byte[] record(int deleted, long phone, int length) {
        ByteBuffer buffer = ByteBuffer.allocate(21 + length);
        buffer.put((byte) deleted).putInt(length).putLong(phone).putLong(1000 + phone);
        return buffer.array();
    }

    private static byte[] concat(byte[]... parts) {
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
        for (byte[] part : parts) {
            out.writeBytes(part);
        }
        return out.toByteArray();
    }

    @FunctionalInterface
    private interface Action {
        void run() throws IOException;
    }

    private static void expectFailure(Action action, String fragment) {
        try {
            action.run();
        } catch (IOException expected) {
            check(expected.getMessage().contains(fragment),
                    "Mensaje esperado '" + fragment + "' y fue: " + expected.getMessage());
            return;
        }
        throw new AssertionError("Debe fallar: " + fragment);
    }

    private static void check(boolean condition, String message) {
        if (!condition) {
            throw new AssertionError(message);
        }
    }
}
