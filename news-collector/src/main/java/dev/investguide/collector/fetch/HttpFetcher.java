package dev.investguide.collector.fetch;

import dev.investguide.collector.CollectorProperties;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

/**
 * Cliente HTTP educado: pausa mínima por domínio, respeita robots.txt (User-agent: *),
 * e recua (backoff) em 429/5xx.
 */
@Component
public class HttpFetcher {

    private static final Logger log = LoggerFactory.getLogger(HttpFetcher.class);

    private final HttpClient client = HttpClient.newBuilder()
            .followRedirects(HttpClient.Redirect.NORMAL)
            .connectTimeout(Duration.ofSeconds(15))
            .build();
    private final String userAgent;
    private final long perDomainDelayMs;
    private final Map<String, Long> lastHit = new ConcurrentHashMap<>();
    private final Map<String, List<String>> robots = new ConcurrentHashMap<>();

    public HttpFetcher(CollectorProperties props) {
        this.userAgent = props.userAgent();
        this.perDomainDelayMs = props.perDomainDelayMs();
    }

    public String get(String url) throws IOException {
        return get(url, false);
    }

    /** ignoreRobots só para o feed_url de fontes marcadas no YAML; páginas de artigos sempre respeitam. */
    public String get(String url, boolean ignoreRobots) throws IOException {
        URI uri = URI.create(url);
        if (!ignoreRobots && !allowedByRobots(uri)) {
            throw new IOException("bloqueado por robots.txt: " + url);
        }
        IOException last = null;
        for (int attempt = 0; attempt < 3; attempt++) {
            politeDelay(uri.getHost());
            try {
                HttpResponse<String> r = client.send(request(uri), HttpResponse.BodyHandlers.ofString());
                int code = r.statusCode();
                if (code == 429 || code >= 500) {
                    last = new IOException("HTTP " + code + " em " + url);
                    sleep((long) Math.pow(2, attempt) * 2000);
                    continue;
                }
                if (code >= 400) {
                    throw new IOException("HTTP " + code + " em " + url);
                }
                return r.body();
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                throw new IOException("interrompido", e);
            }
        }
        throw last;
    }

    private HttpRequest request(URI uri) {
        return HttpRequest.newBuilder(uri)
                .timeout(Duration.ofSeconds(30))
                .header("User-Agent", userAgent)
                .header("Accept-Language", "pt-BR,pt;q=0.9,en;q=0.5")
                .GET().build();
    }

    private void politeDelay(String host) {
        long now = System.currentTimeMillis();
        Long prev = lastHit.put(host, now);
        if (prev != null && now - prev < perDomainDelayMs) {
            sleep(perDomainDelayMs - (now - prev));
            lastHit.put(host, System.currentTimeMillis());
        }
    }

    boolean allowedByRobots(URI uri) {
        String path = uri.getRawPath() == null || uri.getRawPath().isEmpty() ? "/" : uri.getRawPath();
        List<String> disallow = robots.computeIfAbsent(uri.getScheme() + "://" + uri.getHost(), this::loadRobots);
        return disallow.stream().noneMatch(rule -> !rule.isEmpty() && path.startsWith(rule));
    }

    private List<String> loadRobots(String origin) {
        try {
            HttpResponse<String> r = client.send(request(URI.create(origin + "/robots.txt")),
                    HttpResponse.BodyHandlers.ofString());
            return r.statusCode() == 200 ? parseRobots(r.body()) : List.of();
        } catch (IOException | InterruptedException e) {
            log.debug("robots.txt indisponível em {}: {}", origin, e.getMessage());
            return List.of();
        }
    }

    /** Regras Disallow do grupo "User-agent: *". */
    static List<String> parseRobots(String body) {
        java.util.ArrayList<String> rules = new java.util.ArrayList<>();
        boolean inStar = false;
        for (String raw : body.split("\n")) {
            String line = raw.replaceAll("#.*", "").trim();
            int i = line.indexOf(':');
            if (i < 0) {
                continue;
            }
            String key = line.substring(0, i).trim().toLowerCase(Locale.ROOT);
            String value = line.substring(i + 1).trim();
            if (key.equals("user-agent")) {
                inStar = value.equals("*");
            } else if (inStar && key.equals("disallow")) {
                rules.add(value);
            }
        }
        return rules;
    }

    private static void sleep(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
