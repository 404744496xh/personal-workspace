package asia.xiahan.workspace.dto;

import asia.xiahan.workspace.WorkspaceProjectGit;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.util.List;

public record ProjectGitRequest(
    @NotNull @Size(max = 2000) @Valid List<WorkspaceProjectGit.Commit> commits
) {
}
