package dev.investguide.collector.fetch;

import com.rometools.rome.feed.synd.SyndEntry;
import com.rometools.rome.feed.synd.SyndFeed;
import com.rometools.rome.io.FeedException;
import com.rometools.rome.io.SyndFeedInput;
import java.io.IOException;
import java.io.StringReader;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import org.jsoup.Jsoup;
import org.springframework.stereotype.Component;

/** RSS e Atom (portais e feeds de canais do YouTube) via Rome. */
@Component
public class FeedReader {

    public List<FeedItem> parse(String xml, boolean youtube, int limit) throws IOException {
        SyndFeed feed;
        try {
            SyndFeedInput input = new SyndFeedInput();
            input.setAllowDoctypes(false);
            feed = input.build(new StringReader(xml));
        } catch (FeedException | IllegalArgumentException e) {
            throw new IOException("feed inválido: " + e.getMessage(), e);
        }
        List<FeedItem> out = new ArrayList<>();
        for (SyndEntry e : feed.getEntries()) {
            if (out.size() >= limit) {
                break;
            }
            String url = e.getLink() != null ? e.getLink() : e.getUri();
            if (url == null || e.getTitle() == null) {
                continue;
            }
            Instant published = e.getPublishedDate() != null ? e.getPublishedDate().toInstant()
                    : e.getUpdatedDate() != null ? e.getUpdatedDate().toInstant() : null;
            out.add(new FeedItem(e.getTitle().trim(), url.trim(), summary(e), e.getAuthor(), published, youtube));
        }
        return out;
    }

    private static String summary(SyndEntry e) {
        String raw = null;
        if (e.getDescription() != null) {
            raw = e.getDescription().getValue();
        }
        // YouTube guarda a descrição em media:group/media:description
        if ((raw == null || raw.isBlank()) && e.getForeignMarkup() != null) {
            raw = e.getForeignMarkup().stream()
                    .filter(el -> el.getName().equals("group"))
                    .map(el -> el.getChildText("description", el.getNamespace()))
                    .filter(t -> t != null && !t.isBlank())
                    .findFirst().orElse(null);
        }
        return raw == null ? null : Jsoup.parse(raw).text();
    }
}
