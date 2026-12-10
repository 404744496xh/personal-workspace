package asia.xiahan.workspace.dto;

public record AiTestResult(
    boolean ok,
    String model,
    long latencyMs,
    String reply
) {
}
