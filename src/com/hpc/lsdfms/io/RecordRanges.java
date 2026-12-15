package com.hpc.lsdfms.io;

import com.hpc.lsdfms.model.CdrFormat;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.List;

/**
 * Partición de los archivos del dataset en rangos alineados a registros, para repartir el
 * trabajo de INDEX y PACK entre hilos aunque el dataset sea un único archivo.
 *
 * <p>Cada rango pertenece a un solo archivo, empieza y termina en una frontera de registro y
 * los rangos, en orden {@code (fileId, start)}, cubren cada byte de cada archivo exactamente una
 * vez. Un archivo vacío no produce rangos.
 */
public final class RecordRanges {
    /** {@code whole} indica que el rango cubre el archivo completo. */
    public record Range(int fileId, Path path, long start, long end, boolean whole) {
        public long bytes() {
            return end - start;
        }
    }

    private RecordRanges() { }

    /**
     * Devuelve hasta {@code max(parts, archivos no vacíos)} rangos. Si hay al menos
     * {@code parts} archivos no vacíos, cada uno es un rango entero y no se leen cabeceras;
     * si no, los cortes extra se reparten entre archivos proporcionalmente a su tamaño y se
     * buscan recorriendo cabeceras con lecturas posicionales hasta la primera frontera de
     * registro que alcance el objetivo (un registro nunca se parte). Puede haber menos rangos
     * que los pedidos si los registros son grandes respecto al objetivo.
     */
    public static List<Range> partition(List<DatasetFiles.Source> sources, int parts)
            throws IOException {
        if (parts < 1) {
            throw new IllegalArgumentException("parts debe ser >= 1");
        }
        long[] sizes = new long[sources.size()];
        int nonEmpty = 0;
        for (int i = 0; i < sizes.length; i++) {
            sizes[i] = Files.size(sources.get(i).path());
            if (sizes[i] > 0) {
                nonEmpty++;
            }
        }
        int[] pieces = new int[sizes.length];
        for (int i = 0; i < sizes.length; i++) {
            pieces[i] = sizes[i] > 0 ? 1 : 0;
        }
        // Cada pieza extra va al archivo con la pieza media más grande; empate: el de menor id.
        for (int extra = parts - nonEmpty; extra > 0; extra--) {
            int best = -1;
            for (int i = 0; i < sizes.length; i++) {
                if (pieces[i] > 0 && (best < 0
                        || (double) sizes[i] / pieces[i] > (double) sizes[best] / pieces[best])) {
                    best = i;
                }
            }
            if (best < 0) {
                break;
            }
            pieces[best]++;
        }
        List<Range> ranges = new ArrayList<>();
        ByteBuffer scratch = ByteBuffer.allocateDirect(CdrFormat.HEADER_BYTES);
        for (int i = 0; i < sizes.length; i++) {
            var source = sources.get(i);
            if (pieces[i] == 0) {
                continue;
            }
            if (pieces[i] == 1) {
                ranges.add(new Range(source.id(), source.path(), 0, sizes[i], true));
                continue;
            }
            splitFile(source, sizes[i], pieces[i], scratch, ranges);
        }
        return ranges;
    }

    private static void splitFile(DatasetFiles.Source source, long expected, int pieces,
            ByteBuffer scratch, List<Range> out) throws IOException {
        List<long[]> cuts = new ArrayList<>();
        try (FileChannel channel = FileChannel.open(source.path(), StandardOpenOption.READ,
                LinkOption.NOFOLLOW_LINKS)) {
            long size = channel.size();
            if (size != expected) {
                throw new IOException(source.path() + ": el archivo cambió durante la partición");
            }
            long offset = 0;
            long start = 0;
            int next = 1;
            while (offset < size) {
                offset = BinaryFileHandler.nextRecord(channel, source.path(), scratch, offset, size);
                if (next < pieces && offset < size && offset >= target(size, next, pieces)) {
                    cuts.add(new long[]{start, offset});
                    start = offset;
                    while (next < pieces && target(size, next, pieces) <= offset) {
                        next++;
                    }
                }
            }
            cuts.add(new long[]{start, size});
        }
        boolean whole = cuts.size() == 1;
        for (long[] cut : cuts) {
            out.add(new Range(source.id(), source.path(), cut[0], cut[1], whole));
        }
    }

    private static long target(long size, int index, int pieces) {
        return Math.multiplyExact(size, (long) index) / pieces;
    }
}
