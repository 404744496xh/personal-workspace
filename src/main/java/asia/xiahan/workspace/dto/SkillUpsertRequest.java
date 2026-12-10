package asia.xiahan.workspace.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.List;

public record SkillUpsertRequest(
    @NotBlank @Size(max = 200) String title,
    @NotBlank
    @Pattern(regexp = "[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?",
        message = "slug 只能使用小写字母、数字和连字符")
    String slug,
    @Size(max = 1000) String description,
    @Size(max = 200000) String content,
    @Size(max = 200) List<@NotBlank @Size(max = 64) String> projects,
    @Size(max = 20) List<@NotBlank @Size(max = 32) String> tags
) {
}
