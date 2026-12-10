package asia.xiahan.workspace.dto;

import asia.xiahan.workspace.WorkspaceSkill;
import java.util.List;

public record SkillView(
    String name,
    String title,
    String slug,
    String description,
    String content,
    List<String> projects,
    List<String> tags,
    List<FileView> files,
    String source,
    String updatedAt
) {

    public record FileView(
        String path,
        Integer size,
        String contentType,
        boolean text,
        String content
    ) {
        public static FileView of(WorkspaceSkill.FileEntry file) {
            return new FileView(file.getPath(), file.getSize(), file.getContentType(),
                file.isText(), file.getContent());
        }
    }

    public static SkillView of(WorkspaceSkill skill) {
        var spec = skill.getSpec();
        return new SkillView(
            skill.getMetadata().getName(),
            spec.getTitle(),
            spec.getSlug(),
            spec.getDescription(),
            spec.getContent(),
            spec.getProjects() == null ? List.of() : List.copyOf(spec.getProjects()),
            spec.getTags() == null ? List.of() : List.copyOf(spec.getTags()),
            spec.getFiles() == null ? List.of()
                : spec.getFiles().stream().map(FileView::of).toList(),
            spec.getSource(),
            spec.getUpdatedAt()
        );
    }
}
