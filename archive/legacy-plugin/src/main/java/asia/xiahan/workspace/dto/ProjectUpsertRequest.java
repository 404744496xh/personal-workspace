package asia.xiahan.workspace.dto;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.List;

public record ProjectUpsertRequest(
    @NotBlank @Size(max = 200) String title,
    @Size(max = 20) List<@NotBlank @Size(max = 32) String> modules,
    @Pattern(regexp = "NOT_STARTED|DEV|TEST|RELEASED|MAINTENANCE|ARCHIVED|ACCEPTED") String status,
    @Size(max = 100) List<@Valid StatusChangeRequest> statusHistory,
    @Size(max = 2000) String note,
    @Size(max = 20) List<@NotBlank @Size(max = 2000) String> links,
    @Size(max = 10) List<@Valid RepoRequest> repos,
    @Size(max = 10) List<@NotBlank @Size(max = 32) String> tags,
    Boolean reportExcluded,
    @Size(max = 64) String owner,
    @Pattern(regexp = "USER|AGENT") String source
) {

    public record RepoRequest(
        @Size(max = 64) String id,
        @Size(max = 50) String name,
        @Pattern(regexp = "github|gitlab|gitee|bitbucket|other") String platform,
        @Size(max = 500) String url,
        @Size(max = 100) String branch
    ) {
    }

    public record StatusChangeRequest(
        @NotBlank @Pattern(regexp = "NOT_STARTED|DEV|TEST|RELEASED|MAINTENANCE|ARCHIVED|ACCEPTED") String status,
        @NotBlank @Size(max = 40) String startedAt
    ) {
    }
}
