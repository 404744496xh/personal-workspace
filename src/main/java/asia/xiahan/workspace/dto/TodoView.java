package asia.xiahan.workspace.dto;

import asia.xiahan.workspace.WorkspaceTodo;

public record TodoView(
    String name,
    String title,
    String detail,
    String priority,
    String project,
    String module,
    String projectStatus,
    String reporter,
    String dueDate,
    boolean completed,
    String completedAt,
    boolean dismissed,
    String dismissedAt,
    boolean pinned,
    String recurrence,
    String createdAt,
    String source
) {

    public static TodoView of(WorkspaceTodo todo) {
        var spec = todo.getSpec();
        var created = spec.getCreatedAt() != null
            ? spec.getCreatedAt()
            : todo.getMetadata().getCreationTimestamp() == null
                ? null : todo.getMetadata().getCreationTimestamp().toString();
        return new TodoView(
            todo.getMetadata().getName(),
            spec.getTitle(),
            spec.getDetail(),
            spec.getPriority(),
            spec.getProject(),
            spec.getModule(),
            normalizeProjectStatus(spec.getProjectStatus()),
            spec.getReporter(),
            spec.getDueDate(),
            spec.isCompleted(),
            spec.getCompletedAt(),
            spec.isDismissed(),
            spec.getDismissedAt(),
            spec.isPinned(),
            spec.getRecurrence() == null ? "NONE" : spec.getRecurrence(),
            created,
            sourceOf(spec.getSource())
        );
    }

    private static String sourceOf(String source) {
        return "AGENT".equalsIgnoreCase(source) ? "AGENT" : "USER";
    }

    private static String normalizeProjectStatus(String status) {
        return "ACCEPTED".equals(status) ? "ARCHIVED" : status;
    }
}
