package com.hpc.lsdfms.io;

import com.hpc.lsdfms.model.CdrFormat;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.List;

/** Compactación de un archivo a un temporal creado por el llamador bajo exclusión. */
public final class FileCompactor {
    private FileCompactor() { }

    public static void compact(Path source, Path temporary) throws IOException {
        compact(source, 0, Files.size(source), temporary);
    }

    /** Compacta solo el rango alineado a registros; el temporal conserva el orden original. */
    public static void compact(RecordRanges.Range range, Path temporary) throws IOException {
        compact(range.path(), range.start(), range.end(), temporary);
    }

    private static void compact(Path source, long start, long end, Path temporary)
            throws IOException {
        long[] copied = {0};
        ByteBuffer fallback = ByteBuffer.allocateDirect(64 * 1024);
        BinaryFileHandler.FileStats stats;
        try (FileChannel input = FileChannel.open(source, StandardOpenOption.READ,
                LinkOption.NOFOLLOW_LINKS);
                FileChannel output = FileChannel.open(temporary, StandardOpenOption.WRITE,
                        StandardOpenOption.TRUNCATE_EXISTING, LinkOption.NOFOLLOW_LINKS)) {
            stats = BinaryFileHandler.scanRecords(source, start, end, (deleted, length, phone, offset) -> {
                if (!deleted) {
                    long bytes = (long) CdrFormat.HEADER_BYTES + length;
                    FileTransfers.copy(input, output, offset, bytes, fallback);
                    copied[0] += bytes;
                }
            });
            output.force(true);
        }
        var packed = BinaryFileHandler.inspect(temporary);
        if (packed.deleted() != 0 || packed.records() != stats.active()
                || packed.bytes() != copied[0]) {
            throw new IOException("Validación del temporal de PACK fallida: " + temporary);
        }
    }

    /**
     * Concatena los archivos en orden en {@code merged} (se crea o trunca) y lo fuerza a disco.
     * No interpreta registros: los temporales ya vienen compactados y alineados.
     */
    public static void concatenate(List<Path> parts, Path merged) throws IOException {
        try (FileChannel output = FileChannel.open(merged, StandardOpenOption.CREATE,
                StandardOpenOption.WRITE, StandardOpenOption.TRUNCATE_EXISTING,
                LinkOption.NOFOLLOW_LINKS)) {
            for (Path part : parts) {
                try (FileChannel input = FileChannel.open(part, StandardOpenOption.READ,
                        LinkOption.NOFOLLOW_LINKS)) {
                    FileTransfers.copy(input, output, 0, input.size());
                }
            }
            output.force(true);
        }
    }
}
