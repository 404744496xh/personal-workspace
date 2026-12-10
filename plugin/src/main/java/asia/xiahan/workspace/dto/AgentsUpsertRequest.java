package asia.xiahan.workspace.dto;

import jakarta.validation.constraints.Size;

public record AgentsUpsertRequest(
    @Size(max = 200000) String content
) {
}
