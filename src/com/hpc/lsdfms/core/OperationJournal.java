package com.hpc.lsdfms.core;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/** Historial acotado en memoria. Sus lectores no adquieren el bloqueo del dataset. */
public final class OperationJournal {
    private final ArrayDeque<Run> runs = new ArrayDeque<>();

    public synchronized Run begin(String kind, String origin) {
        Run run = new Run(kind, origin);
        runs.addFirst(run);
        while (runs.size() > 20) {
            runs.removeLast();
        }
        return run;
    }

    public synchronized List<Map<String, Object>> snapshot() {
        List<Map<String, Object>> out = new ArrayList<>();
        for (Run run : runs) {
            out.add(run.snapshot());
        }
        return out;
    }

    public static final class Run implements ProcessObserver {
        private final String id = UUID.randomUUID().toString();
        private final String kind;
        private final String origin;
        private final long at = System.currentTimeMillis();
        private final long start = System.nanoTime();
        private final List<Map<String, Object>> events = new ArrayList<>();
        private Map<String, Object> before = Map.of();
        private Map<String, Object> after = Map.of();
        private String status = "running";
        private String error;
        private long durationUs;

        private Run(String kind, String origin) {
            this.kind = kind;
            this.origin = origin;
            phase("wait", "engine");
        }

        @Override
        public synchronized void phase(String phase, String lane) {
            if (events.size() < 128) {
                events.add(Map.of("phase", phase, "lane", lane, "thread",
                        Thread.currentThread().getName(), "elapsedUs", elapsed()));
            }
        }

        public synchronized void before(Map<String, Object> metrics) {
            before = Map.copyOf(metrics);
        }

        public synchronized void finish(Map<String, Object> metrics, Throwable failure) {
            after = Map.copyOf(metrics);
            error = failure == null ? null : failure.getClass().getSimpleName() + ": " + failure.getMessage();
            status = failure == null ? "completed" : "failed";
            phase(status, "engine");
            durationUs = elapsed();
        }

        private long elapsed() {
            return (System.nanoTime() - start) / 1_000L;
        }

        private synchronized Map<String, Object> snapshot() {
            Map<String, Object> out = new LinkedHashMap<>();
            out.put("id", id);
            out.put("kind", kind);
            out.put("origin", origin);
            out.put("at", at);
            out.put("status", status);
            out.put("durationUs", status.equals("running") ? elapsed() : durationUs);
            out.put("before", before);
            out.put("after", after);
            out.put("events", List.copyOf(events));
            out.put("error", error);
            return out;
        }
    }
}
