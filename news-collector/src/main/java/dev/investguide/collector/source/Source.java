package dev.investguide.collector.source;

/** Uma fonte de config/sources.yaml. kind: rss | youtube | html | official. */
public record Source(
        String slug,
        String name,
        String kind,
        String url,
        String feedUrl,
        String category,
        boolean preferred,
        boolean enabled,
        boolean feedIgnoresRobots) {

    /** Fontes que este coletor lê (html fica com o browser agent do analyzer). */
    public boolean collectable() {
        return enabled && feedUrl != null && !"html".equals(kind);
    }
}
