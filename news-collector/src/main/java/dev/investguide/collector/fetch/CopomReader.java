package dev.investguide.collector.fetch;

import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.springframework.stereotype.Component;

/**
 * Comunicados do Copom (JSON público do BCB). Formato:
 * {"conteudo":[{"nro_reuniao":283,"dataReferencia":"2026-12-09","titulo":"..."}]}
 * Lido com regex para não depender da versão do Jackson.
 */
@Component
public class CopomReader {

    private static final Pattern ITEM = Pattern.compile(
            "\\{\\s*\"nro_reuniao\"\\s*:\\s*(\\d+)\\s*,\\s*\"dataReferencia\"\\s*:\\s*\"([0-9-]+)\"\\s*,"
                    + "\\s*\"titulo\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"");

    public List<FeedItem> parse(String json) {
        List<FeedItem> out = new ArrayList<>();
        Matcher m = ITEM.matcher(json);
        while (m.find()) {
            String reuniao = m.group(1);
            LocalDate date = LocalDate.parse(m.group(2));
            String title = m.group(3).replace("\\\"", "\"").replaceAll("\\s+", " ").trim();
            String url = "https://www.bcb.gov.br/publicacoes/comunicadoscopom/cronologicos#" + reuniao;
            out.add(new FeedItem(title, url, title, "Banco Central do Brasil",
                    date.atStartOfDay(ZoneId.of("America/Sao_Paulo")).toInstant(), false));
        }
        return out;
    }
}
