package dev.investguide.collector;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * @param sourcesFile          caminho do config/sources.yaml
 * @param userAgent            User-Agent enviado aos sites
 * @param defaultIntervalMinutes intervalo padrão; a tabela settings (tela Config) tem prioridade
 * @param perDomainDelayMs     pausa mínima entre requisições ao mesmo domínio
 * @param maxItemsPerSource    itens lidos por feed a cada ciclo
 * @param runOnStartup         coleta logo ao subir
 */
@ConfigurationProperties(prefix = "collector")
public record CollectorProperties(
        String sourcesFile,
        String userAgent,
        int defaultIntervalMinutes,
        long perDomainDelayMs,
        int maxItemsPerSource,
        boolean runOnStartup) {
}
