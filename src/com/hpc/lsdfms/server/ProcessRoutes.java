package com.hpc.lsdfms.server;

import com.hpc.lsdfms.core.DatasetService;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.LinkedHashMap;
import java.util.Map;

/** API del panel didáctico; independiente de la consola CDR existente. */
public final class ProcessRoutes {
    private final DatasetService service;
    private final String token;

    public ProcessRoutes(DatasetService service) {
        this.service = service;
        this.token = System.getenv("LSDFMS_ADMIN_TOKEN");
    }

    public void register(Router router) {
        router.route("GET", "/api/processes", r -> {
            Map<String, Object> out = new LinkedHashMap<>(service.processes());
            out.put("controlsEnabled", token != null && !token.isBlank());
            return HttpResponse.json(200, out);
        });
        router.route("POST", "/api/processes/index", r -> {
            authorize(r);
            service.requestIndex();
            return HttpResponse.json(202, Map.of("scheduled", true));
        });
        router.route("POST", "/api/processes/pack", r -> {
            authorize(r);
            service.requestMaintenance();
            return HttpResponse.json(202, Map.of("scheduled", true));
        });
        router.route("POST", "/api/processes/mode", r -> {
            authorize(r);
            var body = Json.parseObject(new String(r.body(), StandardCharsets.UTF_8));
            if (!(body.get("manual") instanceof Boolean manual)) {
                throw new IllegalArgumentException("manual debe ser booleano");
            }
            service.manualMaintenance(manual);
            return HttpResponse.json(200, Map.of("manual", manual));
        });
    }

    private void authorize(HttpRequest request) {
        authorize(request, token);
    }

    static void authorize(HttpRequest request, String token) {
        if (token == null || token.isBlank()) {
            throw new HttpException(503, "Configure LSDFMS_ADMIN_TOKEN para habilitar los controles");
        }
        String supplied = request.headers().getOrDefault("authorization", "");
        if (!MessageDigest.isEqual(("Bearer " + token).getBytes(StandardCharsets.UTF_8),
                supplied.getBytes(StandardCharsets.UTF_8))) {
            throw new HttpException(403, "Clave de demostración incorrecta");
        }
    }
}
