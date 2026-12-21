package asia.xiahan.workspace;

import static io.swagger.v3.oas.annotations.media.Schema.RequiredMode.REQUIRED;

import io.swagger.v3.oas.annotations.media.Schema;
import java.util.ArrayList;
import java.util.List;
import run.halo.app.extension.AbstractExtension;
import run.halo.app.extension.GVK;

@GVK(
    group = "workspace.halo.run",
    version = "v1alpha1",
    kind = "WorkspaceSkill",
    plural = "workspaceskills",
    singular = "workspaceskill"
)
public class WorkspaceSkill extends AbstractExtension {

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

        @Schema(requiredMode = REQUIRED, description = "Skill title", maxLength = 200)
        private String title;

        @Schema(requiredMode = REQUIRED, description = "Unique slug within the owner",
            maxLength = 64)
        private String slug;

        @Schema(description = "When to use this skill", maxLength = 1000)
        private String description;

        @Schema(description = "SKILL.md content", maxLength = 200000)
        private String content;

        @Schema(description = "Associated WorkspaceProject names")
        private List<String> projects = new ArrayList<>();

        @Schema(description = "Tags, de-duplicated by the server")
        private List<String> tags = new ArrayList<>();

        @Schema(description = "Files packaged with the skill")
        private List<FileEntry> files = new ArrayList<>();

        @Schema(
            description = "Who created the skill; AGENT means created by an AI agent",
            allowableValues = {"USER", "AGENT"}
        )
        private String source;

        @Schema(description = "Last update time in ISO-8601, written by the server",
            maxLength = 40)
        private String updatedAt;

        public String getOwner() {
            return owner;
        }

        public void setOwner(String owner) {
            this.owner = owner;
        }

        public String getTitle() {
            return title;
        }

        public void setTitle(String title) {
            this.title = title;
        }

        public String getSlug() {
            return slug;
        }

        public void setSlug(String slug) {
            this.slug = slug;
        }

        public String getDescription() {
            return description;
        }

        public void setDescription(String description) {
            this.description = description;
        }

        public String getContent() {
            return content;
        }

        public void setContent(String content) {
            this.content = content;
        }

        public List<String> getProjects() {
            return projects;
        }

        public void setProjects(List<String> projects) {
            this.projects = projects;
        }

        public List<String> getTags() {
            return tags;
        }

        public void setTags(List<String> tags) {
            this.tags = tags;
        }

        public List<FileEntry> getFiles() {
            return files;
        }

        public void setFiles(List<FileEntry> files) {
            this.files = files;
        }

        public String getSource() {
            return source;
        }

        public void setSource(String source) {
            this.source = source;
        }

        public String getUpdatedAt() {
            return updatedAt;
        }

        public void setUpdatedAt(String updatedAt) {
            this.updatedAt = updatedAt;
        }
    }

    public static class FileEntry {

        @Schema(description = "Path inside the skill package", maxLength = 300)
        private String path;

        @Schema(description = "File size in bytes")
        private Integer size;

        @Schema(description = "MIME type guessed from the file name", maxLength = 100)
        private String contentType;

        @Schema(description = "Whether content is UTF-8 text; binary files store base64")
        private boolean text;

        @Schema(description = "UTF-8 text or base64 content", maxLength = 1500000)
        private String content;

        public String getPath() {
            return path;
        }

        public void setPath(String path) {
            this.path = path;
        }

        public Integer getSize() {
            return size;
        }

        public void setSize(Integer size) {
            this.size = size;
        }

        public String getContentType() {
            return contentType;
        }

        public void setContentType(String contentType) {
            this.contentType = contentType;
        }

        public boolean isText() {
            return text;
        }

        public void setText(boolean text) {
            this.text = text;
        }

        public String getContent() {
            return content;
        }

        public void setContent(String content) {
            this.content = content;
        }
    }
}
