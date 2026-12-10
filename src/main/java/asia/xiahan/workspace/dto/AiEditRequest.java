package asia.xiahan.workspace.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

public record AiEditRequest(
    @Size(max = 200) String title,
    @NotBlank @Size(max = 200000) String content,
    @NotBlank @Size(max = 2000) String instruction
) {
}
