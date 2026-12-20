package dev.investguide.collector;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;
import org.springframework.scheduling.annotation.EnableScheduling;

/**
 * Coletor de notícias e vídeos do Investiment Guide.
 * Lê config/sources.yaml, busca RSS/Atom (portais e canais do YouTube) e o JSON do Copom,
 * extrai o texto das matérias e grava em articles. O analyzer (Python) enriquece depois.
 */
@SpringBootApplication
@EnableScheduling
@ConfigurationPropertiesScan
public class NewsCollectorApplication {

    public static void main(String[] args) {
        SpringApplication.run(NewsCollectorApplication.class, args);
    }
}
