package dev.investguide.collector;

import dev.investguide.collector.store.ArticleStore;
import java.time.Duration;
import java.time.Instant;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.SchedulingConfigurer;
import org.springframework.scheduling.config.ScheduledTaskRegistrar;

/**
 * Agenda a coleta com intervalo relido a cada execução: o valor salvo na tela Config
 * (settings.collect_interval_minutes) vale a partir do próximo ciclo, sem reiniciar.
 */
@Configuration
public class DynamicSchedule implements SchedulingConfigurer {

    private static final Logger log = LoggerFactory.getLogger(DynamicSchedule.class);

    private final CollectorService collector;
    private final ArticleStore store;
    private final CollectorProperties props;

    public DynamicSchedule(CollectorService collector, ArticleStore store, CollectorProperties props) {
        this.collector = collector;
        this.store = store;
        this.props = props;
    }

    int currentIntervalMinutes() {
        try {
            return Math.max(1, store.intervalMinutes().orElse(props.defaultIntervalMinutes()));
        } catch (RuntimeException e) {
            log.warn("não li o intervalo do banco, usando padrão: {}", e.getMessage());
            return props.defaultIntervalMinutes();
        }
    }

    @Override
    public void configureTasks(ScheduledTaskRegistrar registrar) {
        registrar.addTriggerTask(() -> {
            int n = collector.collectAll();
            log.info("coleta concluída: {} itens novos", n);
        }, ctx -> {
            Instant last = ctx.lastCompletion();
            if (last == null) {
                return props.runOnStartup() ? Instant.now().plusSeconds(5)
                        : Instant.now().plus(Duration.ofMinutes(currentIntervalMinutes()));
            }
            return last.plus(Duration.ofMinutes(currentIntervalMinutes()));
        });
    }
}
