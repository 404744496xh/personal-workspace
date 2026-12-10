package asia.xiahan.workspace.dto;

import jakarta.validation.constraints.Size;

public record AiTestRequest(
    @Size(max = 500) String baseUrl,
    @Size(max = 100) String model,
    @Size(max = 500) String apiKey
) {
}
