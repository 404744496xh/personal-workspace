package asia.xiahan.workspace.dto;

import asia.xiahan.workspace.WorkspaceProject;
import java.util.List;

public record ProjectView(
    String name,
    String title,
    List<String> modules,
    String status,
    String note,
    List<String> links,
    List<RepoView> repos,
    List<String> tags,
    List<StatusChangeView> statusHistory,
    String source,
    Boolean reportExcluded
) {

    public record StatusChangeView(String status, String startedAt) {
    }

    public record RepoView(String id, String name, String platform, String url,
        String branch) {
    }

    public static String statusOf(WorkspaceProject project) {
        return statusOf(project.getSpec());
    }

    public static String statusOf(WorkspaceProject.Spec spec) {
        var status = spec.getStatus();
        return normalizeStatus(status == null || status.isBlank() ? "DEV" : status);
    }

    // 旧版本用 ACCEPTED 表示收尾，新模型对应已归档
    private static String normalizeStatus(String status) {
        return "ACCEPTED".equals(status) ? "ARCHIVED" : status;
    }

    public static ProjectView of(WorkspaceProject project) {
        var spec = project.getSpec();
        return new ProjectView(
            project.getMetadata().getName(),
            spec.getTitle(),
            spec.getModules() == null ? List.of() : List.copyOf(spec.getModules()),
            statusOf(spec),
            spec.getNote(),
            spec.getLinks() == null ? List.of() : List.copyOf(spec.getLinks()),
            reposOf(spec),
            spec.getTags() == null ? List.of() : List.copyOf(spec.getTags()),
            historyOf(project),
            sourceOf(spec.getSource()),
            Boolean.TRUE.equals(spec.getReportExcluded())
        );
    }

    private static List<RepoView> reposOf(WorkspaceProject.Spec spec) {
        if (spec.getRepos() == null) {
            return List.of();
        }
        return spec.getRepos().stream()
            .filter(repo -> repo != null && repo.getId() != null && !repo.getId().isBlank())
            .map(repo -> new RepoView(repo.getId(), repo.getName(), repo.getPlatform(),
                repo.getUrl(), repo.getBranch()))
            .toList();
    }

    private static String sourceOf(String source) {
        return "AGENT".equalsIgnoreCase(source) ? "AGENT" : "USER";
    }

    private static List<StatusChangeView> historyOf(WorkspaceProject project) {
        var history = project.getSpec().getStatusHistory();
        if (history != null && !history.isEmpty()) {
            var changes = history.stream()
                .filter(change -> change != null && change.getStatus() != null)
                .map(change -> new StatusChangeView(
                    normalizeStatus(change.getStatus()), change.getStartedAt()))
                .toList();
            if (!changes.isEmpty()) {
                return changes;
            }
        }
        var metadata = project.getMetadata();
        var startedAt = metadata == null || metadata.getCreationTimestamp() == null
            ? null : metadata.getCreationTimestamp().toString();
        return List.of(new StatusChangeView(statusOf(project), startedAt));
    }
}
