package com.hpc.lsdfms.io;

import com.hpc.lsdfms.model.CdrFormat;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Path;
import java.nio.file.LinkOption;
import java.nio.file.StandardOpenOption;

/** Escaneo de cabeceras con memoria constante, sin materializar los payloads. */
public final class BinaryFileHandler {
    private BinaryFileHandler() { }

    public record FileStats(long bytes, long records, long deleted) {
        public long active() {
            return records - deleted;
        }
    }

    @FunctionalInterface
    public interface ActiveRecordConsumer {
        void accept(long phoneNumber, long byteOffset) throws IOException;
    }

    @FunctionalInterface
    public interface RecordConsumer {
        void accept(boolean deleted, int payloadLength, long phoneNumber, long byteOffset)
                throws IOException;
    }

    /** Como {@link RecordConsumer} pero con el timestamp de la cabecera (columnas indexables). */
    @FunctionalInterface
    public interface HeaderConsumer {
        void accept(boolean deleted, int payloadLength, long phoneNumber, long timestamp,
                long byteOffset) throws IOException;
    }

    /** Cabecera de un registro, sin payload. */
    public record Header(boolean deleted, int payloadLength, long phoneNumber, long timestamp) { }

    /** Resultado individual de consulta; no se materializa durante INDEX. */
    public record CdrRecord(long phoneNumber, long timestamp, byte[] payload) { }

    /** Valida estructura y límites; no valida el contenido UTF-8 del payload. */
    public static FileStats inspect(Path path) throws IOException {
        return scan(path, (phone, offset) -> { });
    }

    /** Como {@link #inspect(Path)} sobre {@code [start, end)}, que debe estar alineado a registros. */
    public static FileStats inspect(Path path, long start, long end) throws IOException {
        return scanHeaders(path, start, end, (deleted, length, phone, timestamp, offset) -> { });
    }

    /** Escanea cabeceras de {@code [start, end)} y emite únicamente registros activos. */
    public static FileStats scan(Path path, long start, long end, ActiveRecordConsumer consumer)
            throws IOException {
        return scanHeaders(path, start, end, (deleted, length, phone, timestamp, offset) -> {
            if (!deleted) {
                consumer.accept(phone, offset);
            }
        });
    }

    /** Escanea cabeceras, omite payloads y emite únicamente registros activos. */
    public static FileStats scan(Path path, ActiveRecordConsumer consumer) throws IOException {
        return scanRecords(path, (deleted, length, phone, offset) -> {
            if (!deleted) {
                consumer.accept(phone, offset);
            }
        });
    }

    /** Emite metadatos sin asignar objetos por registro ni cargar payloads. */
    public static FileStats scanRecords(Path path, RecordConsumer consumer) throws IOException {
        return scanHeaders(path, (deleted, length, phone, timestamp, offset) ->
                consumer.accept(deleted, length, phone, offset));
    }

    /** Como {@link #scanRecords(Path, RecordConsumer)} restringido a {@code [start, end)}. */
    public static FileStats scanRecords(Path path, long start, long end, RecordConsumer consumer)
            throws IOException {
        return scanHeaders(path, start, end, (deleted, length, phone, timestamp, offset) ->
                consumer.accept(deleted, length, phone, offset));
    }

    /** Igual que {@link #scanRecords} pero expone también el timestamp de cada cabecera. */
    public static FileStats scanHeaders(Path path, HeaderConsumer consumer) throws IOException {
        try (FileChannel channel = FileChannel.open(path, StandardOpenOption.READ,
                LinkOption.NOFOLLOW_LINKS)) {
            return scanHeaders(channel, path, 0, channel.size(), consumer);
        }
    }

    /**
     * Escanea solo {@code [start, end)}: ambos extremos deben coincidir con fronteras de
     * registro y ningún registro puede cruzar {@code end}. Los offsets emitidos son absolutos.
     */
    public static FileStats scanHeaders(Path path, long start, long end, HeaderConsumer consumer)
            throws IOException {
        try (FileChannel channel = FileChannel.open(path, StandardOpenOption.READ,
                LinkOption.NOFOLLOW_LINKS)) {
            return scanHeaders(channel, path, start, end, consumer);
        }
    }

    private static FileStats scanHeaders(FileChannel channel, Path path, long start, long end,
            HeaderConsumer consumer) throws IOException {
        ByteBuffer header = ByteBuffer.allocateDirect(CdrFormat.HEADER_BYTES)
                .order(CdrFormat.BYTE_ORDER);
        if (start < 0 || start > end || end > channel.size()) {
            throw invalid(path, start, "rango [" + start + ", " + end + ") fuera de límites");
        }
        long offset = start;
        long records = 0;
        long deleted = 0;
        while (offset < end) {
            if (end - offset < CdrFormat.HEADER_BYTES) {
                throw invalid(path, offset, "cabecera truncada");
            }
            header.clear();
            readFully(channel, header, offset);
            header.flip();
            byte flag = header.get();
            int length = header.getInt();
            if (flag != 0 && flag != 1) {
                throw invalid(path, offset, "isDeleted debe ser 0 o 1");
            }
            if (length < 0 || length > end - offset - CdrFormat.HEADER_BYTES) {
                throw invalid(path, offset, "longitud de payload inválida o payload truncado");
            }
            long phone = header.getLong();
            consumer.accept(flag != 0, length, phone, header.getLong(), offset);
            records++;
            deleted += flag;
            offset += CdrFormat.HEADER_BYTES + (long) length;
        }
        return new FileStats(end - start, records, deleted);
    }

    /**
     * Valida la cabecera en {@code offset} y devuelve el offset del registro siguiente; sirve
     * para recorrer fronteras sin materializar payloads. {@code scratch} se reutiliza.
     */
    public static long nextRecord(FileChannel channel, Path path, ByteBuffer scratch, long offset,
            long limit) throws IOException {
        if (limit - offset < CdrFormat.HEADER_BYTES) {
            throw invalid(path, offset, "cabecera truncada");
        }
        scratch.clear();
        scratch.limit(CdrFormat.HEADER_BYTES);
        readFully(channel, scratch, offset);
        scratch.flip();
        byte flag = scratch.get();
        int length = scratch.getInt();
        if (flag != 0 && flag != 1) {
            throw invalid(path, offset, "isDeleted debe ser 0 o 1");
        }
        if (length < 0 || length > limit - offset - CdrFormat.HEADER_BYTES) {
            throw invalid(path, offset, "longitud de payload inválida o payload truncado");
        }
        return offset + CdrFormat.HEADER_BYTES + (long) length;
    }

    /** Lee y verifica una referencia de índice antes de entregar su payload. */
    public static CdrRecord readActive(Path path, long offset, long expectedPhone)
            throws IOException {
        try (FileChannel channel = FileChannel.open(path, StandardOpenOption.READ,
                LinkOption.NOFOLLOW_LINKS)) {
            long size = channel.size();
            if (offset < 0 || offset > size || size - offset < CdrFormat.HEADER_BYTES) {
                throw invalid(path, offset, "offset fuera de límites o cabecera truncada");
            }
            ByteBuffer header = ByteBuffer.allocate(CdrFormat.HEADER_BYTES)
                    .order(CdrFormat.BYTE_ORDER);
            readFully(channel, header, offset);
            header.flip();
            byte flag = header.get();
            int length = header.getInt();
            long phone = header.getLong();
            long timestamp = header.getLong();
            if (flag != 0 || phone != expectedPhone) {
                throw invalid(path, offset, "referencia obsoleta: clave o estado no coincide");
            }
            if (length < 0 || length > size - offset - CdrFormat.HEADER_BYTES) {
                throw invalid(path, offset, "longitud de payload inválida o payload truncado");
            }
            if (length > Runtime.getRuntime().maxMemory() / 4) {
                throw invalid(path, offset, "payload excede el presupuesto de consulta");
            }
            byte[] payload = new byte[length];
            readFully(channel, ByteBuffer.wrap(payload), offset + CdrFormat.HEADER_BYTES);
            return new CdrRecord(phone, timestamp, payload);
        }
    }

    /**
     * Lee la cabecera de un registro (activo o borrado) validando límites y longitud.
     * El llamador mantiene el canal abierto para reutilizarlo entre consultas.
     */
    public static Header readHeader(FileChannel channel, Path path, long offset)
            throws IOException {
        long size = channel.size();
        if (offset < 0 || offset > size || size - offset < CdrFormat.HEADER_BYTES) {
            throw invalid(path, offset, "offset fuera de límites o cabecera truncada");
        }
        ByteBuffer header = ByteBuffer.allocate(CdrFormat.HEADER_BYTES).order(CdrFormat.BYTE_ORDER);
        readFully(channel, header, offset);
        header.flip();
        byte flag = header.get();
        int length = header.getInt();
        long phone = header.getLong();
        long timestamp = header.getLong();
        if (flag != 0 && flag != 1) {
            throw invalid(path, offset, "isDeleted debe ser 0 o 1");
        }
        if (length < 0 || length > size - offset - CdrFormat.HEADER_BYTES) {
            throw invalid(path, offset, "longitud de payload inválida o payload truncado");
        }
        return new Header(flag != 0, length, phone, timestamp);
    }

    /** Lectura posicional completa; evita bucles infinitos si no hay progreso. */
    public static void readFully(FileChannel channel, ByteBuffer buffer, long position)
            throws IOException {
        while (buffer.hasRemaining()) {
            int read = channel.read(buffer, position);
            if (read <= 0) {
                throw new IOException("Lectura incompleta o sin progreso @ byte " + position);
            }
            position += read;
        }
    }

    private static IOException invalid(Path path, long offset, String reason) {
        return new IOException(path + " @ byte " + offset + ": " + reason);
    }
}
