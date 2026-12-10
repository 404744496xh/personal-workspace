package asia.xiahan.workspace.dto;

import asia.xiahan.workspace.WorkspaceProjectAgents;

public record AgentsView(
    String project,
    String content,
    String updatedAt
) {

    public static AgentsView of(WorkspaceProjectAgents agents) {
        var spec = agents.getSpec();
        return new AgentsView(spec.getProject(), spec.getContent(), spec.getUpdatedAt());
    }

    public static AgentsView empty(String project) {
        return new AgentsView(project, "", null);
    }
}
