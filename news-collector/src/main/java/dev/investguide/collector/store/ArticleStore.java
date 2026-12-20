package dev.investguide.collector.store;

import dev.investguide.collector.fetch.FeedItem;
import dev.investguide.collector.source.Source;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.sql.Timestamp;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

/** Acesso às tabelas sources, articles, runs e settings (schema do Flyway em db/migrations). */
@Repository
public class ArticleStore {

    private final JdbcTemplate jdbc;

    public ArticleStore(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public void upsertSources(List<Source> sources) {
        for (Source s : sources) {
            jdbc.update("""
                    INSERT INTO sources (slug, name, kind, url, feed_url, category, preferred, enabled)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name, kind = EXCLUDED.kind, url = EXCLUDED.url,
                      feed_url = EXCLUDED.feed_url, category = EXCLUDED.category, preferred = EXCLUDED.preferred,
                      enabled = EXCLUDED.enabled, updated_at = now()""",
                    s.slug(), s.name(), s.kind(), s.url(), s.feedUrl(), s.category(), s.preferred(), s.enabled());
        }
    }

    public boolean exists(String url) {
        Integer n = jdbc.queryForObject("SELECT count(*) FROM articles WHERE url_hash = ?", Integer.class,
                hash(canonical(url)));
        return n != null && n > 0;
    }

    /** @return true se inseriu (false se já existia). */
    public boolean insert(String sourceSlug, FeedItem item, String content) {
        String url = canonical(item.url());
        int rows = jdbc.update("""
                INSERT INTO articles (source_slug, url, url_hash, kind, title, summary, content, author, published_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (url_hash) DO NOTHING""",
                sourceSlug, url, hash(url), item.video() ? "video" : "article", item.title(), item.summary(), content,
                item.author(), item.publishedAt() == null ? null : Timestamp.from(item.publishedAt()));
        return rows > 0;
    }

    public long startRun(String job) {
        jdbc.update("UPDATE runs SET finished_at = now(), status = 'error', message = 'interrompido antes de terminar' "
                + "WHERE status = 'running' AND started_at < now() - interval '2 hours'");
        return jdbc.queryForObject("INSERT INTO runs (service, job) VALUES ('news-collector', ?) RETURNING id",
                Long.class, job);
    }

    public void finishRun(long id, String status, int items, String message) {
        jdbc.update("UPDATE runs SET finished_at = now(), status = ?, items = ?, message = ? WHERE id = ?",
                status, items, message, id);
    }

    public Optional<Integer> intervalMinutes() {
        List<String> v = jdbc.queryForList("SELECT value::text FROM settings WHERE key = 'collect_interval_minutes'",
                String.class);
        if (v.isEmpty()) {
            return Optional.empty();
        }
        try {
            return Optional.of(Integer.parseInt(v.get(0).replace("\"", "").trim()));
        } catch (NumberFormatException e) {
            return Optional.empty();
        }
    }

    /** Remove fragmentos e parâmetros de rastreamento (utm_*) para deduplicar. */
    public static String canonical(String url) {
        URI u = URI.create(url.trim());
        String query = u.getRawQuery();
        if (query != null) {
            query = java.util.Arrays.stream(query.split("&"))
                    .filter(p -> !p.toLowerCase(Locale.ROOT).startsWith("utm_"))
                    .reduce((a, b) -> a + "&" + b).orElse(null);
        }
        String base = u.getScheme() + "://" + u.getRawAuthority() + (u.getRawPath() == null ? "" : u.getRawPath());
        return query == null || query.isEmpty() ? base : base + "?" + query;
    }

    public static String hash(String url) {
        try {
            byte[] d = MessageDigest.getInstance("SHA-256").digest(url.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(d);
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
