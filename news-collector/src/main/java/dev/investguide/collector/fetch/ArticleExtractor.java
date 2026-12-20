package dev.investguide.collector.fetch;

import java.util.Comparator;
import java.util.List;
import org.jsoup.Jsoup;
import org.jsoup.nodes.Document;
import org.jsoup.nodes.Element;
import org.springframework.stereotype.Component;

/**
 * Extrai o texto principal de uma matéria: tenta seletores comuns de corpo de artigo e,
 * se nenhum servir, pega o bloco com mais texto em parágrafos.
 */
@Component
public class ArticleExtractor {

    private static final List<String> SELECTORS = List.of(
            "[itemprop=articleBody]", "article .entry-content", ".entry-content", ".post-content",
            ".article-body", ".content-text", ".materia-conteudo", "article", "main");
    private static final int MIN_CHARS = 400;

    public String extract(String html, String baseUrl) {
        Document doc = Jsoup.parse(html, baseUrl);
        doc.select("script, style, nav, header, footer, aside, form, figure, .ads, .advertisement, "
                + ".newsletter, .related, .share, .comments").remove();
        for (String sel : SELECTORS) {
            Element el = doc.selectFirst(sel);
            if (el != null) {
                String text = paragraphs(el);
                if (text.length() >= MIN_CHARS) {
                    return text;
                }
            }
        }
        return doc.select("div, section").stream()
                .map(ArticleExtractor::paragraphs)
                .max(Comparator.comparingInt(String::length))
                .filter(t -> t.length() >= MIN_CHARS)
                .orElse(null);
    }

    private static String paragraphs(Element root) {
        StringBuilder sb = new StringBuilder();
        for (Element p : root.select("p, h2, h3, li")) {
            String t = p.text().trim();
            if (t.length() > 30) {
                sb.append(t).append("\n\n");
            }
        }
        return sb.toString().trim();
    }
}
