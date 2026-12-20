package dev.investguide.collector;

import static org.assertj.core.api.Assertions.assertThat;

import dev.investguide.collector.fetch.ArticleExtractor;
import dev.investguide.collector.fetch.CopomReader;
import dev.investguide.collector.fetch.FeedItem;
import dev.investguide.collector.fetch.FeedReader;
import dev.investguide.collector.source.SourceRegistry;
import dev.investguide.collector.store.ArticleStore;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.List;
import org.junit.jupiter.api.Test;

class ParsingTest {

    private static String fixture(String name) throws IOException {
        try (var in = ParsingTest.class.getResourceAsStream("/fixtures/" + name)) {
            return new String(in.readAllBytes(), StandardCharsets.UTF_8);
        }
    }

    @Test
    void readsRssItems() throws IOException {
        List<FeedItem> items = new FeedReader().parse(fixture("portal.xml"), false, 10);
        assertThat(items).hasSize(2);
        assertThat(items.get(0).title()).isEqualTo("Copom mantém Selic em 13,75%");
        assertThat(items.get(0).summary()).isEqualTo("Decisão unânime do comitê.");
        assertThat(items.get(0).publishedAt()).isNotNull();
        assertThat(items.get(0).video()).isFalse();
    }

    @Test
    void readsYoutubeAtomWithMediaDescription() throws IOException {
        List<FeedItem> items = new FeedReader().parse(fixture("youtube.xml"), true, 10);
        assertThat(items).hasSize(1);
        assertThat(items.get(0).url()).isEqualTo("https://www.youtube.com/watch?v=abcdefghijk");
        assertThat(items.get(0).summary()).contains("reserva de emergência");
        assertThat(items.get(0).video()).isTrue();
    }

    @Test
    void respectsLimit() throws IOException {
        assertThat(new FeedReader().parse(fixture("portal.xml"), false, 1)).hasSize(1);
    }

    @Test
    void extractsArticleBodyAndDropsNoise() throws IOException {
        String text = new ArticleExtractor().extract(fixture("article.html"), "https://exemplo.com.br/materia");
        assertThat(text).contains("O Tesouro IPCA+ 2045 pagava").doesNotContain("Assine a newsletter")
                .doesNotContain("Menu principal");
    }

    @Test
    void parsesCopomJson() {
        String json = "{\"conteudo\":[{\"nro_reuniao\":283,\"dataReferencia\":\"2026-12-09\","
                + "\"titulo\":\"283ª reunião - Copom mantém a taxa Selic em 13,75% a.a.\"}]}";
        List<FeedItem> items = new CopomReader().parse(json);
        assertThat(items).singleElement().satisfies(i -> {
            assertThat(i.title()).startsWith("283ª reunião");
            assertThat(i.url()).endsWith("#283");
        });
    }

    @Test
    void canonicalUrlDropsTrackingAndFragment() {
        assertThat(ArticleStore.canonical("https://site.com/a-b?utm_source=x&id=2#top"))
                .isEqualTo("https://site.com/a-b?id=2");
        assertThat(ArticleStore.hash("https://site.com/a")).hasSize(64);
    }

    @Test
    void blocksXpAndPrimoRico() {
        var props = new CollectorProperties("../config/sources.yaml", "ua", 60, 0, 10, false);
        SourceRegistry registry = new SourceRegistry(props);
        assertThat(registry.isBlockedUrl("https://www.infomoney.com.br/mercados/x")).isTrue();
        assertThat(registry.isBlockedUrl("https://conteudos.xpi.com.br/acoes/y")).isTrue();
        assertThat(registry.isBlockedUrl("https://www.moneytimes.com.br/z")).isFalse();
        assertThat(registry.mentionsBlockedName("Primo Rico revela carteira")).isTrue();
        assertThat(registry.all()).anyMatch(s -> s.slug().equals("investidor-sardinha") && s.preferred());
        assertThat(registry.all()).noneMatch(s -> s.url().contains("infomoney"));
    }
}
