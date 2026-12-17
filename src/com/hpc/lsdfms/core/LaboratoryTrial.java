package com.hpc.lsdfms.core;

import java.nio.file.Path;

/** Proceso hijo de heap acotado; no acepta rutas desde HTTP directamente. */
public final class LaboratoryTrial {
    private LaboratoryTrial() { }

    public static void main(String[] args) throws Exception {
        String operation = args[0];
        int workers = Integer.parseInt(args[1]); // 0 = baseline secuencial.
        Path directory = Path.of(args[2]);
        long[] phases = new long[4];
        ProcessObserver observer = (phase, lane) -> {
            long now = System.nanoTime();
            if (lane.equals("pack") && phases[0] == 0) {
                phases[0] = now;
            }
            if (lane.equals("pack") && phase.equals("completed")) {
                phases[1] = now;
            }
            if (lane.equals("index") && phase.equals("count")) {
                phases[2] = now;
            }
            if (lane.equals("index") && phase.equals("completed")) {
                phases[3] = now;
            }
        };
        SequentialEngine sequential = new SequentialEngine(new SequentialEngine.Operations() { }, observer);
        ParallelEngine parallel = workers == 0 ? null : new ParallelEngine(workers,
                new ParallelEngine.Scanner() { }, new SequentialEngine.Operations() { }, observer);
        long start = System.nanoTime();
        long count;
        if (operation.equals("INDEX")) {
            count = parallel == null ? sequential.index(directory) : parallel.index(directory);
        } else {
            count = (parallel == null ? sequential.pack(directory) : parallel.pack(directory)).activeRecords();
        }
        long total = System.nanoTime() - start;
        System.out.println("RESULT\t" + total / 1000 + "\t"
                + (phases[1] - phases[0]) / 1000 + "\t"
                + (phases[3] - phases[2]) / 1000 + "\t" + count);
    }
}
