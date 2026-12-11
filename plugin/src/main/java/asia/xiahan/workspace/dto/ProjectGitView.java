package asia.xiahan.workspace.dto;

import asia.xiahan.workspace.WorkspaceProjectGit;
import java.util.List;

public record ProjectGitView(
    String project,
    String importedAt,
    List<WorkspaceProjectGit.Commit> commits
) {

    public static ProjectGitView of(String project, WorkspaceProjectGit git) {
        var spec = git.getSpec();
        return new ProjectGitView(
            project,
            spec.getImportedAt(),
            spec.getCommits() == null ? List.of() : List.copyOf(spec.getCommits())
        );
    }

    public static ProjectGitView empty(String project) {
        return new ProjectGitView(project, null, List.of());
    }
}
