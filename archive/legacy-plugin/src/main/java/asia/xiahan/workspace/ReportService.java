package asia.xiahan.workspace;

import asia.xiahan.workspace.dto.NoteSummary;
import asia.xiahan.workspace.dto.ProjectView;
import asia.xiahan.workspace.dto.ReportRequest;
import asia.xiahan.workspace.dto.ReportResponse;
import asia.xiahan.workspace.dto.WorkspaceSettingsView;
import java.time.Instant;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeParseException;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import reactor.core.publisher.Mono;
import run.halo.app.core.extension.User;
import run.halo.app.extension.ReactiveExtensionClient;

// 周期报告：后端聚合全部待办、项目与文档，再交给同一个 OpenAI 兼容模型写成 Markdown
@Component
public class ReportService {

    private static final int MAX_PERIOD_DAYS = 366;
    private static final int MAX_DETAIL_CHARS = 200;
    private static final int MAX_NOTE_EXCERPT = 500;
    private static final int MAX_PROJECT_NOTE = 240;
    private static final int MAX_PROJECT_LINKS = 6;
    private static final int MAX_OPEN_ITEMS = 12;
    private static final int MAX_PROJECT_TODOS = 15;
    private static final int MAX_RECENT_NOTES = 2;
    private static final int MAX_RECENT_NOTE_EXCERPT = 240;
    // 历史结构化回顾已下线，但仍要从 AI 报告素材中排除
    private static final Pattern REPORT_TITLE = Pattern.compile(
        "^(?:\\d{4} 年 \\d{1,2} 月工作月报|\\d{4}-\\d{2}-\\d{2} ~ \\d{4}-\\d{2}-\\d{2} 工作周报"
            + "|\\d{4} 年终总结|\\d{4} 年终述职|\\d{4} 年工作年报|\\d{4} 年 \\d{1,2} 月工作回顾"
            + "|\\d{4}-\\d{2}-\\d{2} ~ \\d{4}-\\d{2}-\\d{2} 工作回顾)$");


    private static final String BASE_SYSTEM_PROMPT = """
        你是软件研发团队的工作汇报助手。请根据用户提供的真实工作数据，写一份可以直接发给直属上级或项目群的中文周报 / 月报 / 年终总结正文。
        必须遵守的规则：
        1. 只使用提供的数据和基于数据的合理推断。不要虚构项目、数字、人名或确定日期；推断不出具体日期、验收标准时写「待确认」，不要用空话填充。
        2. 严格按 <requirements> 中的通用写作要求和 <template> 中的结构输出；两者都只是写作指导，不要原样输出说明文字。
        3. 周报使用「本周 / 下周」，月报使用「本月 / 下月」，年终总结使用「本年 / 明年」；模板标题里的时间词要按当前周期替换。正文不要输出一级标题，也不要使用代码围栏。
        4. Markdown 表格最多 6 列，列数以模板为准；只有模板明确允许多行的单元格才用 <br> 分行，其余单元格保持单行。
        5. 按项目组织：只写本周期有动态的活跃项目，没有动态的项目不写；没有跨项目共性时不要合并成空泛总结。
        6. 动笔前先通读全部素材：项目当前阶段与阶段变更、项目说明、本周期新增 / 完成 / 不用处理 / 未完成待办及其详情、本周期文档与近期文档的标题和摘要。
        7. 结果导向，写结果不写过程：每条包含动作、产出、结果或数据变化，项目写清从什么状态到什么状态；禁止流水账、形容词堆砌、只写「做了 / 推进了」。
        8. 进度优先使用数据里的「待办完成率」，写成「进度：XX%」；数据里没有就写「进度：待确认」，不要编造百分比。
        9. 全文控制在一分钟内能读完：领导只关心进展、风险、需要支持和下一步；本周期没有结果时写进度和阶段产出，不虚构结果。
        10. 若数据里给了「报告抬头」，正文第一行原样输出该抬头，再空一行开始第一节；没有就不输出。
        11. 模板没有要求的章节不要自行增加；模板标注「可省略」的章节没有内容时，按模板说明省略或只保留标题。
        """;

    private static final String DEFAULT_REQUIREMENTS = ReportDefaults.REQUIREMENTS;

    private static final String DEFAULT_WEEK_TEMPLATE = ReportDefaults.WEEK_TEMPLATE;

    private static final String DEFAULT_MONTH_TEMPLATE = ReportDefaults.MONTH_TEMPLATE;

    private static final String DEFAULT_YEAR_TEMPLATE = ReportDefaults.YEAR_TEMPLATE;

    private static final ZoneId ZONE = ZoneId.systemDefault();

    private final WorkspaceDataAccess dataAccess;
    private final AiImportService ai;
    private final ReactiveExtensionClient client;
    private final SettingsService settingsService;

    public ReportService(WorkspaceDataAccess dataAccess, AiImportService ai,
        ReactiveExtensionClient client, SettingsService settingsService) {
        this.dataAccess = dataAccess;
        this.ai = ai;
        this.client = client;
        this.settingsService = settingsService;
    }

    public Mono<ReportResponse> generate(String owner, ReportRequest request) {
        var view = request == null || request.view() == null ? "" : request.view().trim();
        if (!view.equals("month") && !view.equals("week") && !view.equals("year")) {
            throw ApiException.badRequest("view 只能是 month、week 或 year");
        }
        var start = parseDate(request.start(), "开始日期");
        var end = parseDate(request.end(), "结束日期");
        if (end.isBefore(start)) {
            throw ApiException.badRequest("结束日期不能早于开始日期");
        }
        if (ChronoUnit.DAYS.between(start, end) > MAX_PERIOD_DAYS) {
            throw ApiException.badRequest("统计周期不能超过一年");
        }
        return settingsService.get(owner).flatMap(settings ->
            reporterName(owner, settings.reportOwnerName()).flatMap(reporter ->
                Mono.zip(
                        dataAccess.listAllTodos(owner).collectList(),
                        dataAccess.listProjects(owner).collectList(),
                        dataAccess.listNotes(owner).collectList(),
                        dataAccess.listProjectGit(owner).collectList())
                    .flatMap(tuple -> {
                        var prompt = buildPrompt(view, start, end, reporter,
                            reportHeader(settings.reportGroupName(), view, start, end),
                            tuple.getT1(), tuple.getT2(), tuple.getT3(), tuple.getT4());
                        var todoName = reportTodoName(tuple.getT1(), view,
                            preferredTodo(settings, view));
                        return ai.chat(owner, systemPrompt(requirementsFor(settings),
                                templateFor(view, settings)), prompt)
                            .map(raw -> new ReportResponse(titleOf(view, start, end),
                                compose(raw), todoName));
                    })));
    }

    // 团队抬头，例如「团队名1130-1206」；未配置团队名时不输出
    private static String reportHeader(String groupName, String view, LocalDate start,
        LocalDate end) {
        if (groupName == null || groupName.isBlank()) return "";
        var group = groupName.trim();
        if (view.equals("year")) {
            return group + start.getYear() + "年终总结";
        }
        if (view.equals("month")) {
            return group + start.getYear() + "年" + start.getMonthValue() + "月";
        }
        return group
            + String.format("%02d%02d", start.getMonthValue(), start.getDayOfMonth())
            + "-" + String.format("%02d%02d", end.getMonthValue(), end.getDayOfMonth());
    }

    // 报告里的负责人：设置里的姓名优先，其次 Halo 昵称，最后用户名
    private Mono<String> reporterName(String owner, String configured) {
        if (configured != null && !configured.isBlank()) {
            return Mono.just(configured.trim());
        }
        return client.fetch(User.class, owner)
            .map(user -> user.getSpec() == null ? null : user.getSpec().getDisplayName())
            .filter(name -> name != null && !name.isBlank())
            .defaultIfEmpty(owner)
            .onErrorResume(error -> Mono.just(owner));
    }

    private static String requirementsFor(WorkspaceSettingsView settings) {
        if (settings.reportRequirements() == null || settings.reportRequirements().isBlank()) {
            return DEFAULT_REQUIREMENTS;
        }
        return settings.reportRequirements();
    }

    private static String templateFor(String view, WorkspaceSettingsView settings) {
        var custom = switch (view) {
            case "month" -> settings.monthTemplate();
            case "year" -> settings.yearTemplate();
            default -> settings.weekTemplate();
        };
        if (custom != null && !custom.isBlank()) {
            return custom;
        }
        return switch (view) {
            case "month" -> DEFAULT_MONTH_TEMPLATE;
            case "year" -> DEFAULT_YEAR_TEMPLATE;
            default -> DEFAULT_WEEK_TEMPLATE;
        };
    }

    private static String systemPrompt(String requirements, String template) {
        var req = requirements == null || requirements.isBlank()
            ? DEFAULT_REQUIREMENTS : requirements;
        var tmpl = template == null || template.isBlank()
            ? DEFAULT_WEEK_TEMPLATE : template;
        return BASE_SYSTEM_PROMPT
            + "\n<requirements>\n" + req.strip()
            + "\n</requirements>\n\n<template>\n" + tmpl.strip() + "\n</template>\n";
    }

    private static LocalDate parseDate(String value, String label) {
        if (value == null || value.isBlank()) {
            throw ApiException.badRequest(label + "不能为空");
        }
        try {
            return LocalDate.parse(value.trim());
        } catch (DateTimeParseException error) {
            throw ApiException.badRequest(label + "格式应为 YYYY-MM-DD");
        }
    }

    // 设置里选定的待办优先；留空或已删除时退回同名匹配（周报 → 写周报，月报 → 写月报…）
    private static String reportTodoName(List<WorkspaceTodo> todos, String view,
        String preferred) {
        var preferredName = preferred == null ? "" : preferred.trim();
        if (!preferredName.isEmpty()) {
            for (var todo : todos) {
                if (todo.getMetadata() != null
                    && preferredName.equals(todo.getMetadata().getName())) {
                    return preferredName;
                }
            }
        }
        var candidates = switch (view) {
            case "month" -> List.of("写月报", "月报");
            case "year" -> List.of("年终总结", "写年终总结", "年终述职");
            default -> List.of("写周报", "周报");
        };
        for (var todo : todos) {
            if (todo.getSpec() != null && todo.getMetadata() != null
                && candidates.contains(todo.getSpec().getTitle())) {
                return todo.getMetadata().getName();
            }
        }
        return "";
    }

    private static String preferredTodo(WorkspaceSettingsView settings, String view) {
        var value = switch (view) {
            case "month" -> settings.autoMonthlyTodo();
            case "year" -> settings.autoYearlyTodo();
            default -> settings.autoWeeklyTodo();
        };
        return value == null ? "" : value.trim();
    }

    private static String titleOf(String view, LocalDate start, LocalDate end) {
        if (view.equals("year")) {
            return start.getYear() + " 年终总结";
        }
        if (view.equals("month")) {
            return start.getYear() + " 年 " + start.getMonthValue() + " 月工作月报";
        }
        return start + " ~ " + end + " 工作周报";
    }

    private String buildPrompt(String view, LocalDate start, LocalDate end, String owner,
        String header, List<WorkspaceTodo> todos, List<WorkspaceProject> projects,
        List<WorkspaceNote> notes, List<WorkspaceProjectGit> gitHistories) {
        // 已归档或标记「不参与汇报」的项目不进入任何报告素材
        var archivedProjectNames = projects.stream()
            .filter(project -> project.getMetadata() != null
                && ("ARCHIVED".equals(ProjectView.statusOf(project))
                    || Boolean.TRUE.equals(project.getSpec() == null ? null
                        : project.getSpec().getReportExcluded())))
            .map(project -> project.getMetadata().getName())
            .collect(Collectors.toSet());
        var activeProjects = projects.stream()
            .filter(project -> project.getMetadata() != null
                && !archivedProjectNames.contains(project.getMetadata().getName()))
            .toList();
        var projectTitles = new LinkedHashMap<String, String>();
        for (var project : activeProjects) {
            if (project.getSpec() == null) continue;
            projectTitles.put(project.getMetadata().getName(), project.getSpec().getTitle());
        }
        var reportTodos = todos.stream()
            .filter(todo -> todo.getSpec() != null)
            .filter(todo -> todo.getSpec().getProject() == null
                || !archivedProjectNames.contains(todo.getSpec().getProject()))
            .toList();
        // 项目级待办完成率，作为报告里的「进度」数据源
        var progressByProject = new LinkedHashMap<String, String>();
        for (var project : activeProjects) {
            if (project.getMetadata() == null) continue;
            var name = project.getMetadata().getName();
            long done = 0;
            long open = 0;
            for (var todo : reportTodos) {
                if (todo.getSpec() == null || !name.equals(todo.getSpec().getProject())) continue;
                if (todo.getSpec().isCompleted()) {
                    done++;
                } else if (!todo.getSpec().isDismissed()) {
                    open++;
                }
            }
            if (done + open > 0) {
                progressByProject.put(name, Math.round(done * 100.0 / (done + open))
                    + "%（完成 " + done + " / 未完成 " + open + "）");
            }
        }
        // 历史报告本身不作为素材，避免下一次报告引用上一次报告
        var sourceNotes = notes.stream()
            .filter(note -> note.getSpec() != null && !isGeneratedReport(note.getSpec().getTitle()))
            .filter(note -> note.getSpec().getProject() == null
                || !archivedProjectNames.contains(note.getSpec().getProject()))
            .toList();

        var created = new ArrayList<WorkspaceTodo>();
        var completed = new ArrayList<WorkspaceTodo>();
        var dismissed = new ArrayList<WorkspaceTodo>();
        for (var todo : reportTodos) {
            if (todo.getSpec() == null) continue;
            if (inPeriod(createdDate(todo), start, end)) created.add(todo);
            if (inPeriod(dateOf(todo.getSpec().getCompletedAt()), start, end)) {
                completed.add(todo);
            }
            if (todo.getSpec().isDismissed()) {
                var dismissedDate = todo.getSpec().getDismissedAt() == null
                    ? createdDate(todo)
                    : dateOf(todo.getSpec().getDismissedAt());
                if (inPeriod(dismissedDate, start, end)) dismissed.add(todo);
            }
        }

        var open = reportTodos.stream()
            .filter(todo -> !todo.getSpec().isCompleted() && !todo.getSpec().isDismissed())
            .toList();
        var staleBefore = LocalDate.now(ZONE).minusDays(7);
        var stale = open.stream()
            .filter(todo -> {
                var date = createdDate(todo);
                return date != null && date.isBefore(staleBefore);
            })
            .toList();
        var today = LocalDate.now(ZONE);
        var overdue = open.stream()
            .filter(todo -> {
                var due = parseDueDate(todo.getSpec().getDueDate());
                return due != null && due.isBefore(today);
            })
            .toList();
        var highPriorityOpen = open.stream()
            .filter(todo -> "HIGH".equals(todo.getSpec().getPriority()))
            .toList();
        var highOpen = highPriorityOpen.size();

        var activeNotes = sourceNotes.stream()
            .filter(note -> note.getSpec() != null)
            .filter(note -> inPeriod(noteDate(note), start, end))
            .toList();
        var notesByProject = activeNotes.stream()
            .collect(Collectors.groupingBy(note -> {
                var project = note.getSpec().getProject();
                return project == null || project.isBlank()
                    || !projectTitles.containsKey(project) ? "" : project;
            }, Collectors.toList()));
        // 本周期外的近期文档也作为阶段目标/里程碑的素材，按更新时间取最近几篇
        var recentNotesByProject = sourceNotes.stream()
            .filter(note -> note.getSpec() != null)
            .filter(note -> !inPeriod(noteDate(note), start, end))
            .filter(note -> {
                var project = note.getSpec().getProject();
                return project != null && projectTitles.containsKey(project);
            })
            .collect(Collectors.groupingBy(note -> note.getSpec().getProject(),
                Collectors.collectingAndThen(Collectors.toList(), list -> list.stream()
                    .sorted(Comparator.comparing(ReportService::noteDate,
                        Comparator.nullsLast(Comparator.reverseOrder())))
                    .limit(MAX_RECENT_NOTES)
                    .toList())));

        // 一个项目可能有多个仓库：按 (仓库, hash) 去重后合并，再按作者时间倒序
        var gitBuckets =
            new LinkedHashMap<String, LinkedHashMap<String, WorkspaceProjectGit.Commit>>();
        for (var history : gitHistories) {
            if (history.getSpec() == null) continue;
            var projectName = history.getSpec().getProject();
            if (projectName == null || !projectTitles.containsKey(projectName)) continue;
            if (history.getSpec().getCommits() == null) continue;
            var repoId = history.getSpec().getRepo() == null ? "" : history.getSpec().getRepo();
            var bucket = gitBuckets.computeIfAbsent(projectName, key -> new LinkedHashMap<>());
            for (var commit : history.getSpec().getCommits()) {
                if (commit == null || !inPeriod(gitCommitDate(commit), start, end)) continue;
                bucket.putIfAbsent(repoId + "|" + commit.getHash(), commit);
            }
        }
        var gitByProject = new LinkedHashMap<String, List<WorkspaceProjectGit.Commit>>();
        gitBuckets.forEach((projectName, bucket) -> {
            if (bucket.isEmpty()) return;
            gitByProject.put(projectName, bucket.values().stream()
                .sorted(Comparator.comparing(
                    (WorkspaceProjectGit.Commit commit) -> gitCommitDate(commit),
                    Comparator.nullsLast(Comparator.reverseOrder())))
                .toList());
        });
        var gitCommitCount = gitByProject.values().stream().mapToInt(List::size).sum();

        var builder = new StringBuilder();
        if (header != null && !header.isBlank()) {
            builder.append("报告抬头：").append(header).append("\n");
        }
        builder.append("统计周期：").append(start).append(" 至 ").append(end)
            .append("（").append(view.equals("year") ? "年报"
                : (view.equals("month") ? "月报" : "周报"))
            .append("，共 ").append(ChronoUnit.DAYS.between(start, end) + 1).append(" 天）\n")
            .append("生成日期：").append(LocalDate.now(ZONE)).append("\n")
            .append("报告人：").append(owner).append("\n")
            .append("统计口径：新增按创建时间；完成按完成时间；不用处理按标记时间（缺失时按创建时间）。\n")
            .append("数据规模：待办 ").append(reportTodos.size()).append(" 条，活跃项目 ")
            .append(activeProjects.size()).append(" 个，文档 ").append(activeNotes.size())
            .append(" 篇，代码提交 ").append(gitCommitCount).append(" 次。\n\n")
            .append("一、按项目的周期动态\n");

        var activeProjectIds = projectTitles.keySet();
        var createdByProject = groupTodosByProject(created, activeProjectIds);
        var completedByProject = groupTodosByProject(completed, activeProjectIds);
        var dismissedByProject = groupTodosByProject(dismissed, activeProjectIds);
        var openByProject = groupTodosByProject(open, activeProjectIds);

        var detailed = "year".equals(view);
        var ordered = new ArrayList<>(activeProjects);
        ordered.sort(Comparator
            .comparingInt((WorkspaceProject project) -> statusRank(project) >= 5 ? 1 : 0)
            .thenComparing(Comparator.comparingInt(
                (WorkspaceProject project) -> statusRank(project)).reversed()));
        var index = 1;
        for (var project : ordered) {
            if (project.getSpec() == null || project.getMetadata() == null) continue;
            var name = project.getMetadata().getName();
            appendProjectGroup(builder, index++, project, start, end,
                createdByProject.getOrDefault(name, List.of()),
                completedByProject.getOrDefault(name, List.of()),
                dismissedByProject.getOrDefault(name, List.of()),
                openByProject.getOrDefault(name, List.of()),
                notesByProject.getOrDefault(name, List.of()),
                recentNotesByProject.getOrDefault(name, List.of()),
                gitByProject.getOrDefault(name, List.of()),
                detailed ? 40 : 20,
                progressByProject.getOrDefault(name, ""),
                detailed, projectTitles);
        }

        var unclassifiedCreated = createdByProject.getOrDefault("", List.of());
        var unclassifiedCompleted = completedByProject.getOrDefault("", List.of());
        var unclassifiedDismissed = dismissedByProject.getOrDefault("", List.of());
        var unclassifiedOpen = openByProject.getOrDefault("", List.of());
        var unclassifiedNotes = notesByProject.getOrDefault("", List.of());
        if (!unclassifiedCreated.isEmpty() || !unclassifiedCompleted.isEmpty()
            || !unclassifiedDismissed.isEmpty() || !unclassifiedOpen.isEmpty()
            || !unclassifiedNotes.isEmpty()) {
            builder.append(index).append(". 未分类\n");
            appendProjectPeriod(builder, unclassifiedCreated, unclassifiedCompleted,
                unclassifiedDismissed, unclassifiedOpen, unclassifiedNotes,
                List.of(), projectTitles, detailed);
        }

        builder.append("\n二、全局未完成与风险\n");
        builder.append("当前未完成 ").append(open.size()).append(" 条，其中创建超过 7 天 ")
            .append(stale.size()).append(" 条，已逾期 ").append(overdue.size())
            .append(" 条，高优先级 ").append(highOpen).append(" 条。\n");
        appendTodoList(builder, "逾期待办", overdue, projectTitles, 8, false);
        appendTodoList(builder, "高优先级未完成", highPriorityOpen, projectTitles, 8, false);
        appendTodoList(builder, "长期未完成", stale, projectTitles, 8, false);

        builder.append("\n请严格按系统提示中的模板撰写报告正文，不要复述数据清单，也不要输出模板说明。"
            + "关键交付与成果、下期计划按项目组织，使用数据中的项目名称；"
            + "按项目和模块归纳，不逐条罗列待办，不编造进度百分比。");
        return builder.toString();
    }

    private static Map<String, List<WorkspaceTodo>> groupTodosByProject(
        List<WorkspaceTodo> todos, Set<String> activeProjectIds) {
        return todos.stream().collect(Collectors.groupingBy(todo -> {
            var project = todo.getSpec() == null ? null : todo.getSpec().getProject();
            return project == null || project.isBlank()
                || !activeProjectIds.contains(project) ? "" : project;
        }, Collectors.toList()));
    }

    private static void appendProjectGroup(StringBuilder builder, int index,
        WorkspaceProject project, LocalDate start, LocalDate end,
        List<WorkspaceTodo> created,
        List<WorkspaceTodo> completed, List<WorkspaceTodo> dismissed,
        List<WorkspaceTodo> open, List<WorkspaceNote> notes,
        List<WorkspaceNote> recentNotes, List<WorkspaceProjectGit.Commit> commits,
        int commitLimit, String progress, boolean detailed,
        Map<String, String> projectTitles) {
        var spec = project.getSpec();
        builder.append(index).append(". ").append(spec.getTitle())
            .append("｜").append(statusLabel(project))
            .append("｜标签：").append(joinOr(spec.getModules(), "无"))
            .append("｜标记：").append(joinOr(spec.getTags(), "无"));
        if (progress != null && !progress.isBlank()) {
            builder.append("｜待办完成率：").append(progress);
        }
        if (spec.getLinks() != null && !spec.getLinks().isEmpty()) {
            var links = spec.getLinks();
            var shown = String.join("、",
                links.subList(0, Math.min(MAX_PROJECT_LINKS, links.size())));
            builder.append("｜链接：").append(shown);
            if (links.size() > MAX_PROJECT_LINKS) {
                builder.append(" 等 ").append(links.size()).append(" 个");
            }
        }
        if (spec.getNote() != null && !spec.getNote().isBlank()) {
            builder.append("｜说明：").append(clip(spec.getNote(), MAX_PROJECT_NOTE));
        }
        var changes = statusChangesInPeriod(project, start, end);
        if (!changes.isEmpty()) {
            builder.append("｜本周期阶段变更：").append(String.join("、", changes));
        }
        builder.append('\n');
        appendProjectPeriod(builder, created, completed, dismissed, open, notes,
            recentNotes, projectTitles, detailed);
        appendGitCommits(builder, commits, commitLimit);
    }

    private static void appendGitCommits(StringBuilder builder,
        List<WorkspaceProjectGit.Commit> commits, int limit) {
        if (commits == null || commits.isEmpty()) return;
        builder.append("   本周期代码提交（").append(commits.size()).append("）：\n");
        for (var commit : commits.subList(0, Math.min(limit, commits.size()))) {
            var date = gitCommitDate(commit);
            builder.append("   - ");
            if (date != null) builder.append(date).append(' ');
            if (commit.getAuthor() != null && !commit.getAuthor().isBlank()) {
                builder.append(commit.getAuthor().trim()).append(' ');
            }
            builder.append(clip(commit.getSubject() == null ? "" : commit.getSubject(), 160))
                .append('\n');
        }
    }

    private static LocalDate gitCommitDate(WorkspaceProjectGit.Commit commit) {
        if (commit == null || commit.getAuthoredAt() == null
            || commit.getAuthoredAt().isBlank()) {
            return null;
        }
        try {
            return OffsetDateTime.parse(commit.getAuthoredAt().trim()).toLocalDate();
        } catch (DateTimeParseException error) {
            return null;
        }
    }

    private static void appendProjectPeriod(StringBuilder builder,
        List<WorkspaceTodo> created, List<WorkspaceTodo> completed,
        List<WorkspaceTodo> dismissed, List<WorkspaceTodo> open,
        List<WorkspaceNote> notes, List<WorkspaceNote> recentNotes,
        Map<String, String> projectTitles, boolean detailed) {
        builder.append("   本周期：新增 ").append(created.size()).append(" 条、完成 ")
            .append(completed.size()).append(" 条、不用处理 ").append(dismissed.size())
            .append(" 条；当前未完成 ").append(open.size()).append(" 条。\n");
        appendTodoList(builder, "新增", created, projectTitles, MAX_PROJECT_TODOS, detailed);
        appendTodoList(builder, "完成", completed, projectTitles, MAX_PROJECT_TODOS, detailed);
        appendTodoList(builder, "不用处理", dismissed, projectTitles, MAX_PROJECT_TODOS, detailed);
        appendTodoList(builder, "当前未完成", open, projectTitles, MAX_OPEN_ITEMS, detailed);
        appendNoteList(builder, "本周期文档", notes, MAX_NOTE_EXCERPT);
        appendNoteList(builder, "近期文档（本周期外）", recentNotes,
            MAX_RECENT_NOTE_EXCERPT);
    }

    private static void appendNoteList(StringBuilder builder, String label,
        List<WorkspaceNote> notes, int maxExcerpt) {
        if (notes == null || notes.isEmpty()) return;
        builder.append("   ").append(label).append("：\n");
        for (var note : notes) {
            var spec = note.getSpec();
            var extras = new ArrayList<String>();
            if (spec.getModule() != null && !spec.getModule().isBlank()) {
                extras.add(spec.getModule());
            }
            if (spec.getTags() != null && !spec.getTags().isEmpty()) {
                extras.add("标记：" + String.join("、", spec.getTags()));
            }
            if (spec.getTodos() != null && !spec.getTodos().isEmpty()) {
                extras.add("关联待办 " + spec.getTodos().size() + " 条");
            }
            var date = noteDate(note);
            if (date != null) extras.add("更新于 " + date);
            builder.append("   - 《").append(spec.getTitle()).append("》");
            if (!extras.isEmpty()) {
                builder.append("（").append(String.join("；", extras)).append("）");
            }
            builder.append('\n');
            var excerpt = NoteSummary.of(note).excerpt();
            if (!excerpt.isBlank()) {
                builder.append("     摘要：").append(clip(excerpt, maxExcerpt))
                    .append('\n');
            }
        }
    }

    private static void appendTodoList(StringBuilder builder, String label,
        List<WorkspaceTodo> todos, Map<String, String> projectTitles, int max,
        boolean detailed) {
        if (todos == null || todos.isEmpty()) return;
        builder.append("   ").append(label).append("（").append(todos.size()).append("）：\n");
        var shown = todos.subList(0, Math.min(max, todos.size()));
        for (var todo : shown) {
            builder.append("     ").append(todoLine(todo, projectTitles, detailed)).append('\n');
        }
        if (todos.size() > max) {
            builder.append("     - 其余 ").append(todos.size() - max).append(" 条已省略\n");
        }
    }

    private static String todoLine(WorkspaceTodo todo, Map<String, String> projectTitles,
        boolean detailed) {
        var spec = todo.getSpec();
        var where = new ArrayList<String>();
        if (spec.getProject() != null && !spec.getProject().isBlank()) {
            where.add(projectTitles.getOrDefault(spec.getProject(), "未分类"));
            if (spec.getModule() != null && !spec.getModule().isBlank()) {
                where.add(spec.getModule());
            }
        } else {
            where.add("未分类");
        }
        var line = new StringBuilder("- [").append(String.join(" / ", where)).append("] ")
            .append(spec.getTitle());
        // 周报/月报只给标题，避免模型把优先级、截止日期、详情原样抄进报告
        if (!detailed) return line.toString();
        var extras = new ArrayList<String>();
        if ("HIGH".equals(spec.getPriority())) extras.add("高优先级");
        if (spec.getReporter() != null && !spec.getReporter().isBlank()) {
            extras.add("提出人 " + spec.getReporter());
        }
        if (spec.getDueDate() != null && !spec.getDueDate().isBlank()) {
            extras.add("截止 " + spec.getDueDate());
        }
        if (spec.getDetail() != null && !spec.getDetail().isBlank()) {
            extras.add("详情：" + clip(spec.getDetail(), MAX_DETAIL_CHARS));
        }
        if (!extras.isEmpty()) {
            line.append("（").append(String.join("；", extras)).append("）");
        }
        return line.toString();
    }

    private static int statusRank(WorkspaceProject project) {
        if (project.getSpec() == null) {
            return 1;
        }
        return statusRank(ProjectView.statusOf(project));
    }

    private static int statusRank(String status) {
        return switch (status) {
            case "NOT_STARTED" -> 0;
            case "TEST" -> 2;
            case "RELEASED" -> 3;
            case "MAINTENANCE" -> 4;
            case "ACCEPTED", "ARCHIVED" -> 5;
            default -> 1;
        };
    }

    private static List<String> statusChangesInPeriod(WorkspaceProject project,
        LocalDate start, LocalDate end) {
        var spec = project.getSpec();
        if (spec == null || spec.getStatusHistory() == null) return List.of();
        var changes = new ArrayList<String>();
        for (var change : spec.getStatusHistory()) {
            if (change == null) continue;
            var date = dateOf(change.getStartedAt());
            if (inPeriod(date, start, end)) {
                changes.add(date + " " + statusLabel(change.getStatus()));
            }
        }
        return changes;
    }

    private static String statusLabel(WorkspaceProject project) {
        return statusLabel(ProjectView.statusOf(project));
    }

    private static String statusLabel(String status) {
        return switch (status) {
            case "NOT_STARTED" -> "未开始";
            case "TEST" -> "测试中";
            case "RELEASED" -> "已上线";
            case "MAINTENANCE" -> "维护中";
            case "ACCEPTED", "ARCHIVED" -> "已归档";
            default -> "开发中";
        };
    }

    private static String joinOr(List<String> values, String fallback) {
        return values == null || values.isEmpty() ? fallback : String.join("、", values);
    }

    private static String clip(String value, int max) {
        var text = value.replaceAll("\\s+", " ").trim();
        return text.length() > max ? text.substring(0, max) + "…" : text;
    }

    private static boolean isGeneratedReport(String title) {
        return title != null && REPORT_TITLE.matcher(title.trim()).matches();
    }

    private static boolean inPeriod(LocalDate date, LocalDate start, LocalDate end) {
        return date != null && !date.isBefore(start) && !date.isAfter(end);
    }

    private static LocalDate createdDate(WorkspaceTodo todo) {
        var date = dateOf(todo.getSpec() == null ? null : todo.getSpec().getCreatedAt());
        if (date == null && todo.getMetadata() != null
            && todo.getMetadata().getCreationTimestamp() != null) {
            date = todo.getMetadata().getCreationTimestamp().atZone(ZONE).toLocalDate();
        }
        return date;
    }

    private static LocalDate noteDate(WorkspaceNote note) {
        var date = dateOf(note.getSpec() == null ? null : note.getSpec().getUpdatedAt());
        if (date == null && note.getMetadata() != null
            && note.getMetadata().getCreationTimestamp() != null) {
            date = note.getMetadata().getCreationTimestamp().atZone(ZONE).toLocalDate();
        }
        return date;
    }

    private static LocalDate dateOf(String value) {
        if (value == null || value.isBlank()) return null;
        try {
            return Instant.parse(value.trim()).atZone(ZONE).toLocalDate();
        } catch (Exception error) {
            return null;
        }
    }

    private static LocalDate parseDueDate(String value) {
        if (value == null || value.isBlank()) return null;
        try {
            return LocalDate.parse(value.trim());
        } catch (DateTimeParseException error) {
            return null;
        }
    }

    private static String compose(String raw) {
        var body = raw == null ? "" : raw.trim();
        if (body.startsWith("```")) {
            var newline = body.indexOf('\n');
            if (newline >= 0) body = body.substring(newline + 1).trim();
            if (body.endsWith("```")) {
                body = body.substring(0, body.length() - 3).trim();
            }
        }
        if (body.startsWith("# ")) {
            var newline = body.indexOf('\n');
            body = newline < 0 ? "" : body.substring(newline + 1).trim();
        }
        if (body.isEmpty()) {
            throw new ApiException(HttpStatus.BAD_GATEWAY, "AI_BAD_OUTPUT",
                "AI 返回内容为空，请重试");
        }
        return body + "\n";
    }
}
