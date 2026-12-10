package asia.xiahan.workspace.dto;

public record WorkspaceSettingsRequest(
    String collapseShortcut,
    String quickTodoShortcut,
    String searchShortcut,
    String aiBaseUrl,
    String aiModel,
    String aiApiKey,
    String reportOwnerName,
    String reportGroupName,
    String reportRequirements,
    String weekTemplate,
    String monthTemplate,
    String yearTemplate,
    Boolean autoWeeklyEnabled,
    Integer autoWeeklyDay,
    String autoWeeklyTime,
    Boolean autoMonthlyEnabled,
    Integer autoMonthlyDay,
    String autoMonthlyTime,
    Boolean autoYearlyEnabled,
    Integer autoYearlyMonth,
    Integer autoYearlyDay,
    String autoYearlyTime
) {
}
