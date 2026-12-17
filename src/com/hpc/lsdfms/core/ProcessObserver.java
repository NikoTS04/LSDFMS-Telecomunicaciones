package com.hpc.lsdfms.core;

/** Observación por fase, nunca por registro. No interviene en las decisiones del motor. */
@FunctionalInterface
public interface ProcessObserver {
    ProcessObserver NONE = (phase, lane) -> { };

    void phase(String phase, String lane);
}
