package dev.investguide.collector.fetch;

import java.time.Instant;

public record FeedItem(String title, String url, String summary, String author, Instant publishedAt, boolean video) {
}
