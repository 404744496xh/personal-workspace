package asia.xiahan.workspace;

import asia.xiahan.workspace.dto.AiImportRequest;
import asia.xiahan.workspace.dto.AiTestRequest;
import asia.xiahan.workspace.dto.AiImportResponse;
import asia.xiahan.workspace.dto.NoteSummaryRequest;
import asia.xiahan.workspace.dto.NoteSummaryResult;
import asia.xiahan.workspace.dto.NoteTemplateRequest;
import asia.xiahan.workspace.dto.ProfileView;
import asia.xiahan.workspace.dto.ReportDefaultsView;
import asia.xiahan.workspace.dto.ReportRequest;
import asia.xiahan.workspace.dto.WorkspaceSettingsRequest;
import java.net.URI;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.web.server.csrf.CsrfToken;
import org.springframework.validation.beanvalidation.LocalValidatorFactoryBean;
import org.springframework.web.reactive.function.server.RouterFunction;
import org.springframework.web.reactive.function.server.RouterFunctions;
import org.springframework.web.reactive.function.server.ServerRequest;
import org.springframework.web.reactive.function.server.ServerResponse;
import reactor.core.publisher.Mono;
import run.halo.app.core.extension.User;
import run.halo.app.extension.ConfigMap;
import run.halo.app.extension.ReactiveExtensionClient;
import run.halo.app.plugin.PluginContext;
import run.halo.app.theme.TemplateNameResolver;
import run.halo.app.theme.router.ModelConst;

@Configuration(proxyBeanMethods = false)
public class WorkspaceConfig {

    private static final int SUMMARY_INPUT_LIMIT = 12000;
    private static final String NOTE_SUMMARY_PROMPT = """
        你是个人知识库的摘要助手。请用中文概括这篇文档的核心内容：
        1. 2-4 句话，最多 150 字；
        2. 只使用给定内容，不要编造；
        3. 直接输出摘要正文，不要标题、列表、代码块或 Markdown 标记。
        """;

    @Bean
    public RouterFunction<ServerResponse> workspaceAiRouter(CurrentUser currentUser,
        AiImportService aiImportService, NoteTemplateService noteTemplateService,
        WorkspaceDataAccess dataAccess, SettingsService settingsService,
        ReportService reportService, ReactiveExtensionClient client) {
        return RouterFunctions.route()
            .POST("/workspace/api/ai-import", request -> aiImport(request, currentUser, aiImportService))
            .POST("/workspace/api/note-summary",
                request -> noteSummary(request, currentUser, aiImportService, dataAccess))
            .GET("/workspace/api/note-templates",
                request -> noteTemplates(currentUser, noteTemplateService))
            .PUT("/workspace/api/note-templates",
                request -> saveNoteTemplates(request, currentUser, noteTemplateService))
            .GET("/workspace/api/settings",
                request -> workspaceSettings(currentUser, settingsService))
            .PUT("/workspace/api/settings",
                request -> saveWorkspaceSettings(request, currentUser, settingsService))
            .GET("/workspace/api/profile",
                request -> workspaceProfile(currentUser, client))
            .POST("/workspace/api/ai-test",
                request -> aiTest(request, currentUser, settingsService, aiImportService))
            .POST("/workspace/api/report",
                request -> generateReport(request, currentUser, reportService))
            .POST("/workspace/api/report-v2",
                request -> generateReport(request, currentUser, reportService))
            .POST("/workspace/api/report-v3",
                request -> generateReport(request, currentUser, reportService))
            .POST("/workspace/api/report-v4",
                request -> generateReport(request, currentUser, reportService))
            .POST("/workspace/api/report-v5",
                request -> generateReport(request, currentUser, reportService))
            .POST("/workspace/api/report-v6",
                request -> generateReport(request, currentUser, reportService))
            .GET("/workspace/api/report-defaults",
                request -> reportDefaults(currentUser))
            .build();
    }

    private static Mono<ServerResponse> workspaceSettings(CurrentUser currentUser,
        SettingsService settingsService) {
        return currentUser.requireUsername()
            .flatMap(settingsService::get)
            .flatMap(WorkspaceConfig::okJson)
            .onErrorResume(ApiException.class, WorkspaceConfig::errorResponse)
            .onErrorResume(error -> errorResponse(new ApiException(HttpStatus.INTERNAL_SERVER_ERROR,
                "INTERNAL_ERROR", "服务暂时不可用，请稍后重试")));
    }

    // 读取当前 Halo 用户的昵称与头像，用于工作台侧栏和账号设置展示；
    // 写入走 Halo 自己的 console 接口，避免插件直接改 User 扩展
    private static Mono<ServerResponse> workspaceProfile(CurrentUser currentUser,
        ReactiveExtensionClient client) {
        return currentUser.requireUsername()
            .flatMap(username -> profileOf(client, username))
            .flatMap(WorkspaceConfig::okJson)
            .onErrorResume(ApiException.class, WorkspaceConfig::errorResponse)
            .onErrorResume(error -> errorResponse(new ApiException(HttpStatus.INTERNAL_SERVER_ERROR,
                "INTERNAL_ERROR", "服务暂时不可用，请稍后重试")));
    }

    private static Mono<ProfileView> profileOf(ReactiveExtensionClient client, String username) {
        return client.fetch(User.class, username)
            .map(WorkspaceConfig::profileOf)
            .defaultIfEmpty(new ProfileView(username, username, ""));
    }

    private static ProfileView profileOf(User user) {
        var metadata = user.getMetadata();
        var username = metadata == null || metadata.getName() == null ? "" : metadata.getName();
        var spec = user.getSpec();
        var displayName = spec == null ? null : spec.getDisplayName();
        if (displayName == null || displayName.isBlank()) {
            displayName = username;
        }
        var avatar = spec == null || spec.getAvatar() == null ? "" : spec.getAvatar();
        return new ProfileView(username, displayName, avatar);
    }

    private static Mono<ServerResponse> reportDefaults(CurrentUser currentUser) {
        return currentUser.requireUsername()
            .map(username -> new ReportDefaultsView(
                ReportDefaults.REQUIREMENTS,
                ReportDefaults.WEEK_TEMPLATE,
                ReportDefaults.MONTH_TEMPLATE,
                ReportDefaults.YEAR_TEMPLATE))
            .flatMap(WorkspaceConfig::okJson)
            .onErrorResume(ApiException.class, WorkspaceConfig::errorResponse)
            .onErrorResume(error -> errorResponse(new ApiException(HttpStatus.INTERNAL_SERVER_ERROR,
                "INTERNAL_ERROR", "服务暂时不可用，请稍后重试")));
    }

    private static Mono<ServerResponse> generateReport(ServerRequest request,
        CurrentUser currentUser, ReportService reportService) {
        return currentUser.requireUsername()
            .flatMap(username -> request.bodyToMono(ReportRequest.class)
                .switchIfEmpty(Mono.error(ApiException.badRequest("请求体不能为空")))
                .flatMap(body -> reportService.generate(username, body)))
            .flatMap(WorkspaceConfig::okJson)
            .onErrorResume(ApiException.class, WorkspaceConfig::errorResponse)
            .onErrorResume(error -> errorResponse(new ApiException(HttpStatus.INTERNAL_SERVER_ERROR,
                "INTERNAL_ERROR", "服务暂时不可用，请稍后重试")));
    }

    private static Mono<ServerResponse> aiTest(ServerRequest request, CurrentUser currentUser,
        SettingsService settingsService, AiImportService aiImportService) {
        return currentUser.requireUsername()
            .flatMap(username -> request.bodyToMono(AiTestRequest.class)
                .switchIfEmpty(Mono.error(ApiException.badRequest("请求体不能为空")))
                .flatMap(body -> aiImportService.testConnection(body.baseUrl(),
                    body.model(), body.apiKey())))
            .flatMap(WorkspaceConfig::okJson)
            .onErrorResume(ApiException.class, WorkspaceConfig::errorResponse)
            .onErrorResume(error -> errorResponse(new ApiException(HttpStatus.INTERNAL_SERVER_ERROR,
                "INTERNAL_ERROR", "服务暂时不可用，请稍后重试")));
    }

    private static Mono<ServerResponse> saveWorkspaceSettings(ServerRequest request,
        CurrentUser currentUser, SettingsService settingsService) {
        return currentUser.requireUsername()
            .flatMap(username -> request.bodyToMono(WorkspaceSettingsRequest.class)
                .switchIfEmpty(Mono.error(ApiException.badRequest("请求体不能为空")))
                .flatMap(body -> settingsService.save(username, body)))
            .flatMap(WorkspaceConfig::okJson)
            .onErrorResume(ApiException.class, WorkspaceConfig::errorResponse)
            .onErrorResume(error -> errorResponse(new ApiException(HttpStatus.INTERNAL_SERVER_ERROR,
                "INTERNAL_ERROR", "服务暂时不可用，请稍后重试")));
    }

    private static Mono<ServerResponse> noteTemplates(CurrentUser currentUser,
        NoteTemplateService noteTemplateService) {
        return currentUser.requireUsername()
            .flatMap(noteTemplateService::get)
            .flatMap(WorkspaceConfig::okJson)
            .onErrorResume(ApiException.class, WorkspaceConfig::errorResponse)
            .onErrorResume(error -> errorResponse(new ApiException(HttpStatus.INTERNAL_SERVER_ERROR,
                "INTERNAL_ERROR", "服务暂时不可用，请稍后重试")));
    }

    private static Mono<ServerResponse> saveNoteTemplates(ServerRequest request,
        CurrentUser currentUser, NoteTemplateService noteTemplateService) {
        return currentUser.requireUsername()
            .flatMap(username -> request.bodyToMono(NoteTemplateRequest.class)
                .switchIfEmpty(Mono.error(ApiException.badRequest("请求体不能为空")))
                .flatMap(body -> noteTemplateService.save(username, body)))
            .flatMap(WorkspaceConfig::okJson)
            .onErrorResume(ApiException.class, WorkspaceConfig::errorResponse)
            .onErrorResume(error -> errorResponse(new ApiException(HttpStatus.INTERNAL_SERVER_ERROR,
                "INTERNAL_ERROR", "服务暂时不可用，请稍后重试")));
    }

    private static Mono<ServerResponse> okJson(Object body) {
        return ServerResponse.ok()
            .contentType(MediaType.APPLICATION_JSON)
            .header("Cache-Control", "no-store")
            .bodyValue(body);
    }

    // 页面会话鉴权的接口不放 /apis 下，避免走 k8s 式 RBAC；CSRF 由 Halo 自带的过滤链校验
    private static Mono<ServerResponse> aiImport(ServerRequest request, CurrentUser currentUser,
        AiImportService aiImportService) {
        return currentUser.findUsername()
            .switchIfEmpty(Mono.error(ApiException.unauthorized()))
            .flatMap(username -> request.bodyToMono(AiImportRequest.class)
                .switchIfEmpty(Mono.error(ApiException.badRequest("请求体为空")))
                .flatMap(body -> {
                    var text = body.text() == null ? "" : body.text();
                    if (text.isBlank()) {
                        return Mono.error(ApiException.badRequest("请先粘贴内容"));
                    }
                    if (text.length() > 20000) {
                        return Mono.error(ApiException.badRequest("粘贴内容不能超过 20000 个字符"));
                    }
                    return aiImportService.analyze(username, text, body.project());
                })
                .map(AiImportResponse::new)
                .flatMap(result -> ServerResponse.ok()
                    .contentType(MediaType.APPLICATION_JSON)
                    .header("Cache-Control", "no-store")
                    .bodyValue(result)))
            .onErrorResume(ApiException.class, error -> errorResponse(error))
            .onErrorResume(error -> errorResponse(new ApiException(HttpStatus.INTERNAL_SERVER_ERROR,
                "INTERNAL_ERROR", "服务暂时不可用，请稍后重试")));
    }

    private static Mono<ServerResponse> noteSummary(ServerRequest request,
        CurrentUser currentUser, AiImportService aiImportService, WorkspaceDataAccess dataAccess) {
        return currentUser.findUsername()
            .switchIfEmpty(Mono.error(ApiException.unauthorized()))
            .flatMap(username -> request.bodyToMono(NoteSummaryRequest.class)
                .switchIfEmpty(Mono.error(ApiException.badRequest("请求体为空")))
                .flatMap(body -> {
                    var content = body.content() == null ? "" : body.content().trim();
                    if (content.isBlank()) {
                        return Mono.error(ApiException.badRequest("文档内容为空，无法生成摘要"));
                    }
                    if (content.length() > 200000) {
                        return Mono.error(ApiException.badRequest("文档内容过长，无法生成摘要"));
                    }
                    var title = body.title() == null ? "" : body.title().trim();
                    var noteName = body.note() == null ? "" : body.note().trim();
                    return aiImportService.chat(username, NOTE_SUMMARY_PROMPT, summaryInput(title, content))
                        .map(String::trim)
                        .flatMap(summary -> summary.isBlank()
                            ? Mono.error(new ApiException(HttpStatus.BAD_GATEWAY, "AI_EMPTY",
                                "AI 没有返回摘要，请重试"))
                            : noteName.isEmpty()
                                ? Mono.just(summary)
                                : dataAccess.updateNoteSummary(username, noteName, summary)
                                    .thenReturn(summary));
                })
                .map(NoteSummaryResult::new)
                .flatMap(WorkspaceConfig::okJson))
            .onErrorResume(ApiException.class, WorkspaceConfig::errorResponse)
            .onErrorResume(error -> errorResponse(new ApiException(
                HttpStatus.INTERNAL_SERVER_ERROR, "INTERNAL_ERROR", "服务暂时不可用，请稍后重试")));
    }

    private static String summaryInput(String title, String content) {
        var text = content;
        if (text.length() > SUMMARY_INPUT_LIMIT) {
            text = text.substring(0, 9000) + "\n...\n"
                + text.substring(text.length() - 3000);
        }
        return (title.isEmpty() ? "" : "标题：" + title + "\n\n") + "正文：\n" + text;
    }

    private static Mono<ServerResponse> errorResponse(ApiException error) {
        return ServerResponse.status(error.getStatus())
            .contentType(MediaType.APPLICATION_JSON)
            .header("Cache-Control", "no-store")
            .bodyValue(Map.of("error", Map.of(
                "code", error.getCode(),
                "message", error.getMessage() == null ? "请求失败" : error.getMessage()
            )));
    }

    @Bean
    public LocalValidatorFactoryBean validator() {
        return new LocalValidatorFactoryBean();
    }

    @Bean
    public RouterFunction<ServerResponse> workspacePageRouter(TemplateNameResolver templateNameResolver,
        CurrentUser currentUser, SettingsService settingsService,
        ReactiveExtensionClient client, ObjectProvider<PluginContext> pluginContextProvider) {
        return RouterFunctions.route()
            .GET("/workspace", request -> renderWorkspace(request, templateNameResolver,
                currentUser, settingsService, client, pluginContextProvider))
            .build();
    }

    private Mono<ServerResponse> renderWorkspace(ServerRequest request,
        TemplateNameResolver templateNameResolver, CurrentUser currentUser,
        SettingsService settingsService, ReactiveExtensionClient client,
        ObjectProvider<PluginContext> pluginContextProvider) {
        return currentUser.findUsername()
            .flatMap(username -> settingsService.get(username).flatMap(settings ->
                profileOf(client, username).flatMap(profile -> {
                    var model = new HashMap<String, Object>();
                    model.put(ModelConst.TEMPLATE_ID, "plugin:personal-workspace:workspace");
                    model.put("username", username);
                    model.put("displayName", profile.displayName());
                    model.put("avatar", profile.avatar());
                    model.put("collapseShortcut", settings.collapseShortcut());
                    model.put("quickTodoShortcut", settings.quickTodoShortcut());
                    model.put("searchShortcut", settings.searchShortcut());
                    var pluginContext = pluginContextProvider.getIfAvailable();
                    model.put("pluginVersion", pluginContext == null ? "" : pluginContext.getVersion());
                    return csrfToken(request).doOnNext(token -> model.put("csrfToken", token))
                        .flatMap(token -> templateNameResolver
                            .resolveTemplateNameOrDefault(request.exchange(), "workspace")
                            .flatMap(templateName -> ServerResponse.ok()
                                .headers(headers -> headers.setCacheControl("no-store"))
                                .render(templateName, model)));
                })))
            .switchIfEmpty(Mono.defer(() -> ServerResponse.status(HttpStatus.FOUND)
                .location(URI.create("/login?redirect_uri="
                    + URLEncoder.encode("/workspace", StandardCharsets.UTF_8)))
                .build()));
    }

    // 渲染时取 CSRF token（含 Halo 的 XOR 编码），前端提交 /workspace/api 下的 JSON 接口时回传
    private static Mono<String> csrfToken(ServerRequest request) {
        Mono<CsrfToken> token = request.exchange().getAttribute(CsrfToken.class.getName());
        if (token == null) return Mono.just("");
        return token.map(CsrfToken::getToken).defaultIfEmpty("")
            .onErrorResume(error -> Mono.just(""));
    }


}
