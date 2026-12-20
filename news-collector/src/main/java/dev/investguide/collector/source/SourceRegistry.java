package dev.investguide.collector.source;

import dev.investguide.collector.CollectorProperties;
import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.springframework.stereotype.Component;
import org.yaml.snakeyaml.Yaml;

/**
 * Carrega fontes e lista de bloqueio do YAML. O bloqueio (grupo XP, Primo Rico) vale para
 * qualquer URL, inclusive links que apareçam dentro de feeds agregadores.
 */
@Component
public class SourceRegistry {

    private final Path file;
    private volatile List<Source> sources = List.of();
    private volatile List<String> blockedDomains = List.of();
    private volatile List<String> blockedNames = List.of();

    public SourceRegistry(CollectorProperties props) {
        this.file = Path.of(props.sourcesFile()).toAbsolutePath().normalize();
        reload();
    }

    @SuppressWarnings("unchecked")
    public synchronized void reload() {
        try (InputStream in = Files.newInputStream(file)) {
            load(new Yaml().load(in));
        } catch (IOException e) {
            throw new IllegalStateException("não consegui ler " + file, e);
        }
    }

    @SuppressWarnings("unchecked")
    void load(Map<String, Object> root) {
        Map<String, Object> block = (Map<String, Object>) root.getOrDefault("blocklist", Map.of());
        blockedDomains = lower((List<String>) block.getOrDefault("domains", List.of()));
        blockedNames = lower((List<String>) block.getOrDefault("names", List.of()));
        List<Source> out = new ArrayList<>();
        for (Map<String, Object> s : (List<Map<String, Object>>) root.getOrDefault("sources", List.of())) {
            out.add(new Source(
                    (String) s.get("slug"), (String) s.get("name"), (String) s.get("kind"), (String) s.get("url"),
                    (String) s.get("feed_url"), (String) s.get("category"),
                    Boolean.TRUE.equals(s.get("preferred")), !Boolean.FALSE.equals(s.get("enabled")),
                    Boolean.TRUE.equals(s.get("feed_ignores_robots"))));
        }
        sources = List.copyOf(out);
    }

    private static List<String> lower(List<String> values) {
        return values.stream().map(v -> v.toLowerCase(Locale.ROOT)).toList();
    }

    public List<Source> all() {
        return sources;
    }

    public boolean isBlockedUrl(String url) {
        String host;
        try {
            host = URI.create(url.trim()).getHost();
        } catch (IllegalArgumentException e) {
            return true;
        }
        if (host == null) {
            return true;
        }
        String h = host.toLowerCase(Locale.ROOT);
        return blockedDomains.stream().anyMatch(d -> h.equals(d) || h.endsWith("." + d));
    }

    /** Matérias assinadas ou sobre nomes bloqueados (ex.: vídeo de convidado do Primo Rico). */
    public boolean mentionsBlockedName(String text) {
        if (text == null) {
            return false;
        }
        String t = text.toLowerCase(Locale.ROOT);
        return blockedNames.stream().anyMatch(t::contains);
    }
}
