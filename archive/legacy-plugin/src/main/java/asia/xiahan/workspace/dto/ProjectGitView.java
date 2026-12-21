package asia.xiahan.workspace.dto;

import asia.xiahan.workspace.WorkspaceProject;
import asia.xiahan.workspace.WorkspaceProjectGit;
import java.time.OffsetDateTime;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;

public record ProjectGitView(
    String project,
    String importedAt,
    List<WorkspaceProjectGit.Commit> commits,
    List<RepoSummary> repos
) {

    public record RepoSummary(String id, String name, String platform, String url,
        String branch, String importedAt, int commitCount) {
    }

    public static ProjectGitView of(String project, List<WorkspaceProjectGit> rows,
        List<WorkspaceProject.Repo> projectRepos) {
        var byRepo = new LinkedHashMap<String, WorkspaceProjectGit>();
        for (var row : rows) {
            if (row == null || row.getSpec() == null) {
                continue;
            }
            var repo = row.getSpec().getRepo() == null ? "" : row.getSpec().getRepo();
            var current = byRepo.get(repo);
            if (current == null || compareImported(current, row) < 0) {
                byRepo.put(repo, row);
            }
        }

        var commits = new ArrayList<WorkspaceProjectGit.Commit>();
        for (var entry : byRepo.entrySet()) {
            var spec = entry.getValue().getSpec();
            if (spec.getCommits() == null) {
                continue;
            }
            for (var commit : spec.getCommits()) {
                var copy = summary(commit);
                copy.setRepo(entry.getKey());
                commits.add(copy);
            }
        }
        commits.sort(Comparator.comparing(
            (WorkspaceProjectGit.Commit commit) -> parseDate(commit.getAuthoredAt()),
            Comparator.nullsLast(Comparator.reverseOrder())));

        var repos = new ArrayList<RepoSummary>();
        if (projectRepos != null) {
            for (var repo : projectRepos) {
                if (repo == null || repo.getId() == null || repo.getId().isBlank()) {
                    continue;
                }
                var row = byRepo.get(repo.getId());
                repos.add(new RepoSummary(repo.getId(), nameOf(repo), repo.getPlatform(),
                    repo.getUrl(), repo.getBranch(),
                    row == null || row.getSpec() == null ? null : row.getSpec().getImportedAt(),
                    row == null || row.getSpec() == null || row.getSpec().getCommits() == null
                        ? 0 : row.getSpec().getCommits().size()));
            }
        }
        var legacy = byRepo.get("");
        if (legacy != null) {
            repos.add(0, new RepoSummary("", "未关联仓库", null, null, null,
                legacy.getSpec().getImportedAt(),
                legacy.getSpec().getCommits() == null ? 0 : legacy.getSpec().getCommits().size()));
        }

        String importedAt = byRepo.values().stream()
            .map(row -> row.getSpec().getImportedAt())
            .filter(value -> value != null && !value.isBlank())
            .max(String::compareTo)
            .orElse(null);
        return new ProjectGitView(project, importedAt, commits, repos);
    }

    public static ProjectGitView empty(String project) {
        return new ProjectGitView(project, null, List.of(), List.of());
    }

    private static String nameOf(WorkspaceProject.Repo repo) {
        return repo.getName() == null || repo.getName().isBlank()
            ? repo.getId() : repo.getName();
    }

    private static int compareImported(WorkspaceProjectGit left, WorkspaceProjectGit right) {
        var a = left.getSpec().getImportedAt();
        var b = right.getSpec().getImportedAt();
        return String.valueOf(a).compareTo(String.valueOf(b));
    }

    private static OffsetDateTime parseDate(String value) {
        if (value == null || value.isBlank()) {
            return null;
        }
        try {
            return OffsetDateTime.parse(value.trim());
        } catch (DateTimeParseException error) {
            return null;
        }
    }

    // 列表不返回提交正文，点击某条时再通过详情接口取，避免一次传回几百条正文
    private static WorkspaceProjectGit.Commit summary(WorkspaceProjectGit.Commit source) {
        var copy = new WorkspaceProjectGit.Commit();
        copy.setHash(source.getHash());
        copy.setParents(source.getParents());
        copy.setAuthor(source.getAuthor());
        copy.setAuthoredAt(source.getAuthoredAt());
        copy.setSubject(source.getSubject());
        copy.setRefs(source.getRefs());
        copy.setRepo(source.getRepo());
        return copy;
    }
}
