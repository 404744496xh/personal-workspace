package asia.xiahan.workspace;

import asia.xiahan.workspace.dto.WorkspaceSettingsRequest;
import asia.xiahan.workspace.dto.WorkspaceSettingsView;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Map;
import org.springframework.dao.OptimisticLockingFailureException;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import reactor.core.publisher.Flux;
import reactor.core.publisher.Mono;
import run.halo.app.core.extension.User;
import run.halo.app.extension.ConfigMap;
import run.halo.app.extension.Metadata;
import run.halo.app.extension.ReactiveExtensionClient;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

// 工作台设置按 owner 隔离：每个用户一份快捷键、AI、报告模板与自动生成配置
@Component
public class SettingsService {

    private static final String USER_CONFIG = "personal-workspace-user-settings";
    private static final String LEGACY_CONFIG = "personal-workspace-config";
    private static final String DEFAULT_COLLAPSE = "z+d+v";
    private static final String DEFAULT_QUICK_TODO = "n+t";
    private static final String DEFAULT_SEARCH = "s+s";
    private static final String DEFAULT_TIME = "18:00";
    private static final JsonMapper JSON_MAPPER = JsonMapper.builder().build();

    private final ReactiveExtensionClient client;

    public SettingsService(ReactiveExtensionClient client) {
        this.client = client;
    }

    public Mono<WorkspaceSettingsView> get(String owner) {
        return readUserConfig(owner)
            .switchIfEmpty(legacyView(owner))
            .defaultIfEmpty(defaults());
    }

    public Mono<WorkspaceSettingsView> save(String owner, WorkspaceSettingsRequest request) {
        var view = normalize(request);
        return saveOnce(owner, view)
            .retryWhen(reactor.util.retry.Retry.max(1)
                .filter(OptimisticLockingFailureException.class::isInstance))
            .onErrorMap(OptimisticLockingFailureException.class,
                error -> ApiException.conflict("设置已被修改，请重试"))
            .thenReturn(view);
    }

    public record AutoReportSettings(String ownerUsername, boolean weeklyEnabled,
                                     int weeklyDay, String weeklyTime, boolean monthlyEnabled,
                                     int monthlyDay, String monthlyTime, boolean yearlyEnabled,
                                     int yearlyMonth, int yearlyDay, String yearlyTime) {
    }

    // 定时任务扫描所有用户自己的开关与时间
    public Flux<AutoReportSettings> autoSettings() {
        return client.fetch(ConfigMap.class, USER_CONFIG)
            .flatMapMany(configMap -> Flux.fromIterable(
                configMap.getData() == null ? Map.<String, String>of().entrySet()
                    : configMap.getData().entrySet()))
            .concatMap(entry -> Mono.fromCallable(() -> {
                var view = readView(entry.getValue());
                return new AutoReportSettings(entry.getKey(),
                    Boolean.TRUE.equals(view.autoWeeklyEnabled()),
                    intValue(view.autoWeeklyDay(), 5, 1, 7),
                    normalizeTime(view.autoWeeklyTime()),
                    Boolean.TRUE.equals(view.autoMonthlyEnabled()),
                    intValue(view.autoMonthlyDay(), 0, 0, 31),
                    normalizeTime(view.autoMonthlyTime()),
                    Boolean.TRUE.equals(view.autoYearlyEnabled()),
                    intValue(view.autoYearlyMonth(), 12, 1, 12),
                    intValue(view.autoYearlyDay(), 31, 1, 31),
                    normalizeTime(view.autoYearlyTime()));
            }))
            .onErrorResume(error -> Flux.empty());
    }

    private Mono<WorkspaceSettingsView> readUserConfig(String owner) {
        return client.fetch(ConfigMap.class, USER_CONFIG)
            .mapNotNull(configMap -> configMap.getData() == null
                ? null : configMap.getData().get(owner))
            .map(SettingsService::readView);
    }

    private Mono<WorkspaceSettingsView> legacyView(String owner) {
        return client.fetch(ConfigMap.class, LEGACY_CONFIG)
            .flatMap(configMap -> isAdmin(owner)
                .flatMap(admin -> admin
                    ? Mono.just(fromLegacy(configMap.getData()))
                    : Mono.just(defaults())))
            .defaultIfEmpty(defaults());
    }

    private Mono<Void> saveOnce(String owner, WorkspaceSettingsView view) {
        var json = JSON_MAPPER.writeValueAsString(view);
        return client.fetch(ConfigMap.class, USER_CONFIG)
            .flatMap(configMap -> {
                var data = configMap.getData() == null
                    ? new LinkedHashMap<String, String>()
                    : new LinkedHashMap<>(configMap.getData());
                data.put(owner, json);
                configMap.setData(data);
                return client.update(configMap);
            })
            .switchIfEmpty(Mono.defer(() -> {
                var configMap = new ConfigMap();
                var metadata = new Metadata();
                metadata.setName(USER_CONFIG);
                configMap.setMetadata(metadata);
                var data = new HashMap<String, String>();
                data.put(owner, json);
                configMap.setData(data);
                return client.create(configMap);
            }))
            .then();
    }

    private static WorkspaceSettingsView normalize(WorkspaceSettingsRequest request) {
        return new WorkspaceSettingsView(
            shortcut(request.collapseShortcut(), DEFAULT_COLLAPSE),
            shortcut(request.quickTodoShortcut(), DEFAULT_QUICK_TODO),
            shortcut(request.searchShortcut(), DEFAULT_SEARCH),
            text(request.aiBaseUrl(), 500),
            text(request.aiModel(), 100),
            text(request.aiApiKey(), 500),
            text(request.reportOwnerName(), 64),
            text(request.reportGroupName(), 64),
            text(request.reportRequirements(), 20000),
            text(request.weekTemplate(), 20000),
            text(request.monthTemplate(), 20000),
            text(request.yearTemplate(), 20000),
            Boolean.TRUE.equals(request.autoWeeklyEnabled()),
            intValue(request.autoWeeklyDay(), 5, 1, 7),
            normalizeTime(request.autoWeeklyTime()),
            text(request.autoWeeklyTodo(), 64),
            Boolean.TRUE.equals(request.autoMonthlyEnabled()),
            intValue(request.autoMonthlyDay(), 0, 0, 31),
            normalizeTime(request.autoMonthlyTime()),
            text(request.autoMonthlyTodo(), 64),
            Boolean.TRUE.equals(request.autoYearlyEnabled()),
            intValue(request.autoYearlyMonth(), 12, 1, 12),
            intValue(request.autoYearlyDay(), 31, 1, 31),
            normalizeTime(request.autoYearlyTime()),
            text(request.autoYearlyTodo(), 64)
        );
    }

    private static WorkspaceSettingsView defaults() {
        return new WorkspaceSettingsView(DEFAULT_COLLAPSE, DEFAULT_QUICK_TODO, DEFAULT_SEARCH,
            "", "", "", "", "", ReportDefaults.REQUIREMENTS, ReportDefaults.WEEK_TEMPLATE,
            ReportDefaults.MONTH_TEMPLATE, ReportDefaults.YEAR_TEMPLATE,
            false, 5, DEFAULT_TIME, "", false, 0, DEFAULT_TIME, "", false, 12, 31, DEFAULT_TIME,
            "");
    }

    private static WorkspaceSettingsView fromLegacy(Map<String, String> data) {
        var basic = parse(data == null ? null : data.get("basic"));
        var ai = parse(data == null ? null : data.get("ai"));
        var week = value(ai, "reportTemplate", "");
        if (week.contains("正文 900-1600 字") && week.contains("## 一、结论")) {
            week = "";
        }
        return new WorkspaceSettingsView(
            value(basic, "collapseShortcut", DEFAULT_COLLAPSE),
            value(basic, "quickTodoShortcut", DEFAULT_QUICK_TODO),
            value(basic, "searchShortcut", DEFAULT_SEARCH),
            value(ai, "aiBaseUrl", ""),
            value(ai, "aiModel", ""),
            value(ai, "aiApiKey", ""),
            value(ai, "reportOwnerName", ""),
            value(ai, "reportGroupName", ""),
            ReportDefaults.REQUIREMENTS,
            week == null || week.isBlank() ? ReportDefaults.WEEK_TEMPLATE : week,
            ReportDefaults.MONTH_TEMPLATE,
            ReportDefaults.YEAR_TEMPLATE,
            false, 5, DEFAULT_TIME, "", false, 0, DEFAULT_TIME, "", false, 12, 31,
            DEFAULT_TIME, "");
    }

    private static WorkspaceSettingsView readView(String json) {
        try {
            var view = JSON_MAPPER.readValue(json, WorkspaceSettingsView.class);
            return new WorkspaceSettingsView(
                shortcut(view.collapseShortcut(), DEFAULT_COLLAPSE),
                shortcut(view.quickTodoShortcut(), DEFAULT_QUICK_TODO),
                shortcut(view.searchShortcut(), DEFAULT_SEARCH),
                view.aiBaseUrl() == null ? "" : view.aiBaseUrl(),
                view.aiModel() == null ? "" : view.aiModel(),
                view.aiApiKey() == null ? "" : view.aiApiKey(),
                view.reportOwnerName() == null ? "" : view.reportOwnerName(),
                view.reportGroupName() == null ? "" : view.reportGroupName(),
                blankTo(view.reportRequirements(), ReportDefaults.REQUIREMENTS),
                blankTo(view.weekTemplate(), ReportDefaults.WEEK_TEMPLATE),
                blankTo(view.monthTemplate(), ReportDefaults.MONTH_TEMPLATE),
                blankTo(view.yearTemplate(), ReportDefaults.YEAR_TEMPLATE),
                Boolean.TRUE.equals(view.autoWeeklyEnabled()),
                intValue(view.autoWeeklyDay(), 5, 1, 7),
                normalizeTime(view.autoWeeklyTime()),
                blankTo(view.autoWeeklyTodo(), ""),
                Boolean.TRUE.equals(view.autoMonthlyEnabled()),
                intValue(view.autoMonthlyDay(), 0, 0, 31),
                normalizeTime(view.autoMonthlyTime()),
                blankTo(view.autoMonthlyTodo(), ""),
                Boolean.TRUE.equals(view.autoYearlyEnabled()),
                intValue(view.autoYearlyMonth(), 12, 1, 12),
                intValue(view.autoYearlyDay(), 31, 1, 31),
                normalizeTime(view.autoYearlyTime()),
                blankTo(view.autoYearlyTodo(), ""));
        } catch (Exception error) {
            return defaults();
        }
    }

    private static JsonNode parse(String json) {
        if (json == null || json.isBlank()) return null;
        try {
            return JSON_MAPPER.readTree(json);
        } catch (Exception error) {
            return null;
        }
    }

    private static String value(JsonNode node, String key, String fallback) {
        if (node == null) return fallback;
        var value = node.get(key);
        if (value == null || value.isNull()) return fallback;
        var text = value.asString();
        return text == null || text.isBlank() ? fallback : text;
    }

    private static String blankTo(String value, String fallback) {
        return value == null || value.isBlank() ? fallback : value;
    }

    private static String text(String raw, int max) {
        var value = raw == null ? "" : raw.trim();
        if (value.length() > max) {
            throw ApiException.badRequest("设置项过长，最多 " + max + " 个字符");
        }
        return value;
    }

    private static String shortcut(String raw, String fallback) {
        var value = raw == null ? "" : raw.trim();
        if (value.isEmpty()) return fallback;
        if (value.length() > 32) {
            throw ApiException.badRequest("快捷键不能超过 32 个字符");
        }
        return value;
    }

    private static int intValue(Integer raw, int fallback, int min, int max) {
        if (raw == null) return fallback;
        return raw < min || raw > max ? fallback : raw;
    }

    private static String normalizeTime(String raw) {
        var value = raw == null ? "" : raw.trim();
        return value.matches("([01]\\d|2[0-3]):[0-5]\\d") ? value : DEFAULT_TIME;
    }

    private Mono<Boolean> isAdmin(String owner) {
        return client.fetch(User.class, owner)
            .map(user -> {
                var annotations = user.getMetadata() == null ? null
                    : user.getMetadata().getAnnotations();
                var roles = annotations == null ? null
                    : annotations.get("rbac.authorization.halo.run/role-names");
                return roles != null
                    && (roles.contains("\"super-role\"") || roles.contains("\"admin\""));
            })
            .defaultIfEmpty(false)
            .onErrorResume(error -> Mono.just(false));
    }
}
