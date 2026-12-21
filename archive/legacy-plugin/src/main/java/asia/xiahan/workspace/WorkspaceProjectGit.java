package asia.xiahan.workspace;

import static io.swagger.v3.oas.annotations.media.Schema.RequiredMode.REQUIRED;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.List;
import run.halo.app.extension.AbstractExtension;
import run.halo.app.extension.GVK;

@GVK(
    group = "workspace.halo.run",
    version = "v1alpha1",
    kind = "WorkspaceProjectGit",
    plural = "workspaceprojectgits",
    singular = "workspaceprojectgit"
)
public class WorkspaceProjectGit extends AbstractExtension {

    private Spec spec;

    public Spec getSpec() {
        return spec;
    }

    public void setSpec(Spec spec) {
        this.spec = spec;
    }

    public static class Spec {

        @Schema(
            requiredMode = REQUIRED,
            description = "Halo username of the owner, written by the server",
            maxLength = 64
        )
        private String owner;

        @Schema(requiredMode = REQUIRED, description = "WorkspaceProject name", maxLength = 64)
        private String project;

        @Schema(description = "Repository id from WorkspaceProject.repos; empty for legacy data",
            maxLength = 64)
        private String repo;

        @Schema(description = "Last import time in ISO-8601, written by the server",
            maxLength = 40)
        private String importedAt;

        @Schema(description = "Imported commits, newest first")
        private List<Commit> commits;

        public String getOwner() {
            return owner;
        }

        public void setOwner(String owner) {
            this.owner = owner;
        }

        public String getProject() {
            return project;
        }

        public String getRepo() {
            return repo;
        }

        public void setRepo(String repo) {
            this.repo = repo == null ? "" : repo;
        }

        public void setProject(String project) {
            this.project = project;
        }

        public String getImportedAt() {
            return importedAt;
        }

        public void setImportedAt(String importedAt) {
            this.importedAt = importedAt;
        }

        public List<Commit> getCommits() {
            return commits;
        }

        public void setCommits(List<Commit> commits) {
            this.commits = commits;
        }
    }

    public static class Commit {

        @Schema(requiredMode = REQUIRED, description = "Full commit hash", maxLength = 64)
        @NotBlank
        @Pattern(regexp = "[0-9a-fA-F]{7,64}")
        private String hash;

        @Schema(description = "Parent commit hashes")
        @Size(max = 20)
        private List<@Pattern(regexp = "[0-9a-fA-F]{7,64}") String> parents;

        @Schema(description = "Author name", maxLength = 100)
        @Size(max = 100)
        private String author;

        @Schema(description = "Author date in ISO-8601; empty for --oneline imports",
            maxLength = 40)
        @Size(max = 40)
        private String authoredAt;

        @Schema(description = "Commit subject", maxLength = 500)
        @Size(max = 500)
        private String subject;

        @Schema(description = "Commit body without subject", maxLength = 20000)
        @Size(max = 20000)
        private String body;

        @Schema(description = "Refs such as branches and tags")
        @Size(max = 50)
        private List<@Size(max = 200) String> refs;

        @Schema(description = "Repository id this commit belongs to", maxLength = 64)
        private String repo;

        public String getHash() {
            return hash;
        }

        public void setHash(String hash) {
            this.hash = hash;
        }

        public List<String> getParents() {
            return parents;
        }

        public void setParents(List<String> parents) {
            this.parents = parents;
        }

        public String getAuthor() {
            return author;
        }

        public void setAuthor(String author) {
            this.author = author;
        }

        public String getAuthoredAt() {
            return authoredAt;
        }

        public void setAuthoredAt(String authoredAt) {
            this.authoredAt = authoredAt;
        }

        public String getSubject() {
            return subject;
        }

        public void setSubject(String subject) {
            this.subject = subject;
        }

        public String getRepo() {
            return repo;
        }

        public void setRepo(String repo) {
            this.repo = repo;
        }

        public String getBody() {
            return body;
        }

        public void setBody(String body) {
            this.body = body;
        }

        public List<String> getRefs() {
            return refs;
        }

        public void setRefs(List<String> refs) {
            this.refs = refs;
        }
    }
}
