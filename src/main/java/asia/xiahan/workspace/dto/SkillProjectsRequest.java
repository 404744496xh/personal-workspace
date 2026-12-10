package asia.xiahan.workspace.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import java.util.List;

public record SkillProjectsRequest(
    @Size(max = 200) List<@NotBlank @Size(max = 64) String> projects
) {
}
