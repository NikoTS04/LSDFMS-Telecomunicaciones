package com.hpc.lsdfms.core;

import com.hpc.lsdfms.io.DatasetAccess;
import java.io.IOException;
import java.nio.file.Path;

/**
 * Se detiene en un punto conocido para probar terminación real desde otro proceso.
 * Fases: {@code merge} (unificado listo, antes del COMMIT), {@code before} (tras el COMMIT, antes
 * de mover el unificado), {@code after} (unificado ya movido, sin reindexar) e {@code index}.
 */
public final class PackCrashProbe {
    private PackCrashProbe() { }

    public static void main(String[] args) throws Exception {
        String phase = args[1];
        SequentialEngine.Operations operations = new SequentialEngine.Operations() {
            @Override
            public void commit(DatasetAccess access) throws IOException {
                if ("merge".equals(phase)) {
                    park();
                }
                SequentialEngine.Operations.super.commit(access);
            }

            @Override
            public void replace(Path temporary, Path target) throws IOException {
                boolean data = target.getFileName().toString().endsWith(".dat");
                if (("index".equals(phase) && !data)
                        || (("before".equals(phase) || "after".equals(phase)) && data)) {
                    if ("after".equals(phase)) {
                        SequentialEngine.Operations.super.replace(temporary, target);
                    }
                    park();
                }
                SequentialEngine.Operations.super.replace(temporary, target);
            }
        };
        if (args.length > 2 && "parallel".equals(args[2])) {
            new ParallelEngine(2, operations).pack(Path.of(args[0]));
        } else {
            new SequentialEngine(operations).pack(Path.of(args[0]));
        }
    }

    private static void park() throws IOException {
        System.out.println("READY");
        System.out.flush();
        // Python mantiene stdin abierto hasta terminar abruptamente esta JVM.
        System.in.read();
        throw new IOException("Probe liberado sin terminación");
    }
}
