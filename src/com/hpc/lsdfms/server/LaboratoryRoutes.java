package com.hpc.lsdfms.server;

import com.hpc.lsdfms.core.Laboratory;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Laboratorio opt-in; su clave es la misma de los controles de Procesos. */
public final class LaboratoryRoutes {
    private final Laboratory laboratory;
    private final String token = System.getenv("LSDFMS_ADMIN_TOKEN");
    private final boolean enabled = "true".equals(System.getenv("LSDFMS_LAB_ENABLED"));

    public LaboratoryRoutes(Laboratory laboratory) {
        this.laboratory = laboratory;
    }

    public void register(Router router) {
        router.route("GET", "/api/lab/runs", r -> {
            var state = new LinkedHashMap<>(laboratory.snapshot());
            state.put("enabled", enabled && token != null && !token.isBlank());
            return HttpResponse.json(200, state);
        });
        router.route("POST", "/api/lab/runs", r -> {
            ProcessRoutes.authorize(r, token);
            if (!enabled) {
                throw new HttpException(503, "Configure LSDFMS_LAB_ENABLED=true para habilitar el laboratorio");
            }
            var body = Json.parseObject(new String(r.body(), StandardCharsets.UTF_8));
            if (!(body.get("operation") instanceof String operation)
                    || !(body.get("repetitions") instanceof Long repetitions)
                    || !(body.get("workers") instanceof String requested)
                    || !(body.get("injectDeletes") instanceof Boolean injectDeletes)) {
                throw new IllegalArgumentException("Faltan operation, repetitions, workers o injectDeletes");
            }
            if (repetitions < 1 || repetitions > 3) {
                throw new IllegalArgumentException("Use 1–3 repeticiones");
            }
            List<Integer> workers = new ArrayList<>();
            if (!requested.matches("[124](,[124]){0,2}")) {
                throw new IllegalArgumentException("workers debe ser texto CSV con valores 1,2,4");
            }
            for (String value : requested.split(",")) {
                workers.add(Integer.parseInt(value));
            }
            String id = laboratory.start(operation, repetitions.intValue(), workers, injectDeletes);
            return HttpResponse.json(202, Map.of("id", id));
        });
    }
}
