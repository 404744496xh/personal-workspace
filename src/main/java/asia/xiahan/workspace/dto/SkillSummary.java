package asia.xiahan.workspace.dto;

import asia.xiahan.workspace.WorkspaceSkill;
import java.util.List;

public record SkillSummary(
    String name,
    String title,
    String slug,
    String description,
    List<String> projects,
    List<String> tags,
    int fileCount,
    int totalSize,
    String source,
    String updatedAt
) {

    public static SkillSummary of(WorkspaceSkill skill) {
        var spec = skill.getSpec();
        var files = spec.getFiles() == null ? List.<WorkspaceSkill.FileEntry>of()
            : spec.getFiles();
        return new SkillSummary(
            skill.getMetadata().getName(),
            spec.getTitle(),
            spec.getSlug(),
            spec.getDescription(),
            spec.getProjects() == null ? List.of() : List.copyOf(spec.getProjects()),
            spec.getTags() == null ? List.of() : List.copyOf(spec.getTags()),
            files.size(),
            files.stream().mapToInt(file -> file.getSize() == null ? 0 : file.getSize()).sum(),
            spec.getSource(),
            spec.getUpdatedAt()
        );
    }
}
