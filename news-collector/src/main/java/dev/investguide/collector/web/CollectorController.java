package dev.investguide.collector.web;

import dev.investguide.collector.CollectorService;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RestController;

/** Gatilho manual e status (o dashboard fala com o analyzer; isto é para uso local e testes). */
@RestController
public class CollectorController {

    private final CollectorService collector;

    public CollectorController(CollectorService collector) {
        this.collector = collector;
    }

    @PostMapping("/collect")
    public ResponseEntity<Map<String, Object>> collect() {
        if (collector.isRunning()) {
            return ResponseEntity.status(409).body(Map.of("status", "já está coletando"));
        }
        CompletableFuture.runAsync(collector::collectAll);
        return ResponseEntity.accepted().body(Map.of("status", "iniciado"));
    }

    @GetMapping("/status")
    public Map<String, Object> status() {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("running", collector.isRunning());
        out.put("lastRunAt", collector.lastRunAt());
        out.put("lastResult", collector.lastResult());
        return out;
    }
}
