package asia.xiahan.workspace.dto;

import java.util.List;

public record SkillImportResult(
    int total,
    List<SkillSummary> imported,
    List<SkippedSkill> skipped
) {

    public record SkippedSkill(String slug, String title, String reason) {
    }
}
