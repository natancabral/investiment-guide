package dev.investguide.collector;

import dev.investguide.collector.fetch.ArticleExtractor;
import dev.investguide.collector.fetch.CopomReader;
import dev.investguide.collector.fetch.FeedItem;
import dev.investguide.collector.fetch.FeedReader;
import dev.investguide.collector.fetch.HttpFetcher;
import dev.investguide.collector.source.Source;
import dev.investguide.collector.source.SourceRegistry;
import dev.investguide.collector.store.ArticleStore;
import java.io.IOException;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

/** Um ciclo de coleta: todas as fontes habilitadas, gravando em articles e em runs. */
@Service
public class CollectorService {

    private static final Logger log = LoggerFactory.getLogger(CollectorService.class);

    private final SourceRegistry registry;
    private final HttpFetcher http;
    private final FeedReader feeds;
    private final ArticleExtractor extractor;
    private final CopomReader copom;
    private final ArticleStore store;
    private final int maxItems;
    private final AtomicBoolean running = new AtomicBoolean(false);
    private volatile Map<String, String> lastResult = Map.of();
    private volatile Instant lastRunAt;

    public CollectorService(SourceRegistry registry, HttpFetcher http, FeedReader feeds, ArticleExtractor extractor,
                            CopomReader copom, ArticleStore store, CollectorProperties props) {
        this.registry = registry;
        this.http = http;
        this.feeds = feeds;
        this.extractor = extractor;
        this.copom = copom;
        this.store = store;
        this.maxItems = props.maxItemsPerSource();
    }

    /** @return quantos itens novos foram gravados, ou -1 se já havia um ciclo rodando. */
    public int collectAll() {
        if (!running.compareAndSet(false, true)) {
            return -1;
        }
        long runId = store.startRun("collect");
        int total = 0;
        Map<String, String> result = new LinkedHashMap<>();
        try {
            registry.reload();
            store.upsertSources(registry.all());
            for (Source s : registry.all()) {
                if (!s.collectable()) {
                    continue;
                }
                try {
                    int n = collect(s);
                    total += n;
                    result.put(s.slug(), "ok: " + n + " novos");
                } catch (IOException | RuntimeException e) {
                    log.warn("fonte {} falhou: {}", s.slug(), e.getMessage());
                    result.put(s.slug(), "erro: " + e.getMessage());
                }
            }
            long errors = result.values().stream().filter(v -> v.startsWith("erro")).count();
            store.finishRun(runId, "ok", total, errors == 0 ? null : errors + " fonte(s) com erro");
            return total;
        } catch (RuntimeException e) {
            store.finishRun(runId, "error", total, e.getMessage());
            throw e;
        } finally {
            lastResult = result;
            lastRunAt = Instant.now();
            running.set(false);
        }
    }

    int collect(Source s) throws IOException {
        String body = http.get(s.feedUrl(), s.feedIgnoresRobots());
        List<FeedItem> items = "official".equals(s.kind()) ? copom.parse(body)
                : feeds.parse(body, "youtube".equals(s.kind()), maxItems);
        int inserted = 0;
        for (FeedItem item : items) {
            if (registry.isBlockedUrl(item.url()) || registry.mentionsBlockedName(item.title())
                    || registry.mentionsBlockedName(item.author()) || store.exists(item.url())) {
                continue;
            }
            String content = null;
            if ("rss".equals(s.kind())) {
                try {
                    content = extractor.extract(http.get(item.url()), item.url());
                } catch (IOException e) {
                    log.debug("sem corpo para {}: {}", item.url(), e.getMessage());
                }
            }
            if (store.insert(s.slug(), item, content)) {
                inserted++;
            }
        }
        return inserted;
    }

    public boolean isRunning() {
        return running.get();
    }

    public Map<String, String> lastResult() {
        return lastResult;
    }

    public Instant lastRunAt() {
        return lastRunAt;
    }
}
