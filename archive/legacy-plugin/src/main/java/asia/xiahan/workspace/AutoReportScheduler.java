package asia.xiahan.workspace;

import asia.xiahan.workspace.dto.ReportRequest;
import jakarta.annotation.PostConstruct;
import jakarta.annotation.PreDestroy;
import java.time.DayOfWeek;
import java.time.Duration;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.HashMap;
import java.util.concurrent.atomic.AtomicBoolean;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import reactor.core.Disposable;
import reactor.core.publisher.Flux;
import reactor.core.publisher.Mono;
import run.halo.app.extension.ConfigMap;
import run.halo.app.extension.Metadata;
import run.halo.app.extension.ReactiveExtensionClient;

// 定时生成报告：周五 / 月末 / 12 月 31 日按设置的时间执行，结果写成同名文档
@Component
public class AutoReportScheduler {

    private static final Logger log = LoggerFactory.getLogger(AutoReportScheduler.class);
    private static final String STATE_CONFIG = "personal-workspace-auto-report";
    private static final ZoneId ZONE = ZoneId.systemDefault();
    private static final String DEFAULT_TIME = "18:00";

    private final SettingsService settingsService;
    private final ReportService reportService;
    private final WorkspaceDataAccess dataAccess;
    private final ReactiveExtensionClient client;
    private final AtomicBoolean running = new AtomicBoolean(false);
    private Disposable subscription;

    public AutoReportScheduler(SettingsService settingsService, ReportService reportService,
        WorkspaceDataAccess dataAccess, ReactiveExtensionClient client) {
        this.settingsService = settingsService;
        this.reportService = reportService;
        this.dataAccess = dataAccess;
        this.client = client;
    }

    @PostConstruct
    public void start() {
        subscription = Flux.interval(Duration.ofSeconds(30), Duration.ofMinutes(1))
            .onBackpressureDrop()
            .concatMap(tick -> check()
                .onErrorResume(error -> {
                    log.warn("Auto report tick failed: {}", error.toString());
                    return Mono.empty();
                }))
            .subscribe();
        log.info("Auto report scheduler started");
    }

    @PreDestroy
    public void stop() {
        if (subscription != null) {
            subscription.dispose();
        }
    }

    private Mono<Void> check() {
        if (!running.compareAndSet(false, true)) {
            return Mono.empty();
        }
        var now = LocalDateTime.now(ZONE);
        return settingsService.autoSettings()
            .concatMap(settings -> {
                var owner = settings.ownerUsername();
                if (owner == null || owner.isBlank()) {
                    return Mono.empty();
                }
                var today = now.toLocalDate();
                var clock = clock(now);
                if (settings.weeklyEnabled()
                    && now.getDayOfWeek().getValue() == settings.weeklyDay()
                    && due(clock, normalizeTime(settings.weeklyTime()))) {
                    var start = today.with(DayOfWeek.MONDAY);
                    return runOnce("week", owner, start, start.plusDays(6), today);
                }
                var monthlyDay = settings.monthlyDay() == 0
                    ? today.lengthOfMonth()
                    : Math.min(settings.monthlyDay(), today.lengthOfMonth());
                if (settings.monthlyEnabled()
                    && today.getDayOfMonth() == monthlyDay
                    && due(clock, normalizeTime(settings.monthlyTime()))) {
                    return runOnce("month", owner, today.withDayOfMonth(1),
                        today.withDayOfMonth(today.lengthOfMonth()), today);
                }
                var yearlyDay = Math.min(settings.yearlyDay(),
                    today.withMonth(settings.yearlyMonth()).lengthOfMonth());
                if (settings.yearlyEnabled()
                    && now.getMonthValue() == settings.yearlyMonth()
                    && now.getDayOfMonth() == yearlyDay
                    && due(clock, normalizeTime(settings.yearlyTime()))) {
                    return runOnce("year", owner, LocalDate.of(today.getYear(), 1, 1),
                        LocalDate.of(today.getYear(), 12, 31), today);
                }
                return Mono.empty();
            })
            .onErrorResume(error -> {
                log.warn("Auto report settings failed: {}", error.toString());
                return Mono.empty();
            })
            .then()
            .doFinally(signal -> running.set(false));
    }

    private Mono<Void> runOnce(String view, String owner, LocalDate start, LocalDate end,
        LocalDate today) {
        var key = owner + ":" + view;
        return readState(key)
            .flatMap(last -> {
                if (today.toString().equals(last)) {
                    return Mono.empty();
                }
                return reportService.generate(owner,
                        new ReportRequest(view, start.toString(), end.toString()))
                    .flatMap(response -> dataAccess.saveReportNote(owner, response.title(),
                        response.content(), response.todo()))
                    .then(markState(key, today))
                    .doOnSuccess(ignored -> log.info(
                        "Auto report generated: view={}, period={}~{}", view, start, end))
                    .onErrorResume(error -> {
                        log.warn("Auto report {} failed: {}", view, error.toString());
                        return markState(key, today);
                    });
            });
    }

    private Mono<String> readState(String key) {
        return client.fetch(ConfigMap.class, STATE_CONFIG)
            .map(configMap -> configMap.getData() == null
                ? "" : configMap.getData().getOrDefault(key, ""))
            .defaultIfEmpty("")
            .onErrorResume(error -> Mono.just(""));
    }

    private Mono<Void> markState(String key, LocalDate date) {
        return client.fetch(ConfigMap.class, STATE_CONFIG)
            .flatMap(configMap -> {
                var data = configMap.getData() == null
                    ? new HashMap<String, String>() : new HashMap<>(configMap.getData());
                data.put(key, date.toString());
                configMap.setData(data);
                return client.update(configMap);
            })
            .switchIfEmpty(Mono.defer(() -> {
                var configMap = new ConfigMap();
                var metadata = new Metadata();
                metadata.setName(STATE_CONFIG);
                configMap.setMetadata(metadata);
                var data = new HashMap<String, String>();
                data.put(key, date.toString());
                configMap.setData(data);
                return client.create(configMap);
            }))
            .then();
    }

    private static String clock(LocalDateTime now) {
        return String.format("%02d:%02d", now.getHour(), now.getMinute());
    }

    // 到点后当天内允许补跑，避免应用重启错过精确分钟
    private static boolean due(String clock, String scheduled) {
        return clock.compareTo(scheduled) >= 0;
    }

    private static String normalizeTime(String value) {
        if (value == null || !value.matches("([01]\\d|2[0-3]):[0-5]\\d")) {
            return DEFAULT_TIME;
        }
        return value;
    }
}
