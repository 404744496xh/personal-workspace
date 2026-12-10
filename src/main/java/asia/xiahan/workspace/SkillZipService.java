package asia.xiahan.workspace;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import java.util.zip.ZipOutputStream;
import org.springframework.stereotype.Component;

// Skill 包：内存解析 zip，文本内联、二进制 base64，不落盘、不依赖附件
@Component
public class SkillZipService {

    private static final int MAX_ZIP_BYTES = 10 * 1024 * 1024;
    private static final int MAX_TOTAL_BYTES = 10 * 1024 * 1024;
    private static final int MAX_STORED_BYTES = 2 * 1024 * 1024;
    private static final int MAX_SKILLS = 50;
    private static final int MAX_FILE_BYTES = 1024 * 1024;
    private static final int MAX_FILES = 200;
    private static final int MAX_PATH_CHARS = 300;

    private static final Set<String> TEXT_EXTENSIONS = Set.of(
        "md", "markdown", "txt", "json", "json5", "yaml", "yml", "toml", "ini", "cfg", "conf",
        "py", "js", "mjs", "cjs", "ts", "tsx", "jsx", "vue", "sh", "bash", "zsh", "fish",
        "ps1", "bat", "cmd", "java", "kt", "kts", "go", "rs", "rb", "php", "pl", "lua",
        "sql", "html", "htm", "css", "scss", "less", "xml", "svg", "csv", "tsv", "graphql",
        "proto", "dockerfile", "makefile", "gitignore", "editorconfig", "env", "lock"
    );

    public record ParsedSkill(String title, String slug, String description, String content,
                              List<WorkspaceSkill.FileEntry> files) {
    }

    public List<ParsedSkill> parseAll(byte[] bytes) {
        if (bytes == null || bytes.length == 0) {
            throw ApiException.badRequest("Skill 包为空");
        }
        if (bytes.length > MAX_ZIP_BYTES) {
            throw ApiException.payloadTooLarge();
        }
        var entries = new LinkedHashMap<String, byte[]>();
        long total = 0;
        try (var zip = new ZipInputStream(new ByteArrayInputStream(bytes),
            StandardCharsets.UTF_8)) {
            ZipEntry entry;
            while ((entry = zip.getNextEntry()) != null) {
                if (entry.isDirectory()) continue;
                var path = normalizePath(entry.getName());
                if (path == null) continue;
                var data = readEntry(zip, path);
                total += data.length;
                if (total > MAX_TOTAL_BYTES) {
                    throw ApiException.badRequest("Skill 包解压后超过 10MB");
                }
                if (entries.size() >= MAX_FILES) {
                    throw ApiException.badRequest("Skill 包文件数超过 " + MAX_FILES);
                }
                entries.put(path, data);
            }
        } catch (IOException error) {
            throw ApiException.badRequest("Skill 包无法解析，请上传 zip 文件");
        }
        if (entries.isEmpty()) {
            throw ApiException.badRequest("Skill 包没有文件");
        }
        var prefix = commonPrefix(entries.keySet());
        var normalized = new LinkedHashMap<String, byte[]>();
        for (var entry : entries.entrySet()) {
            var path = prefix.isEmpty() ? entry.getKey()
                : entry.getKey().substring(prefix.length());
            if (!path.isBlank()) normalized.put(path, entry.getValue());
        }
        var skillPaths = findSkillMdPaths(normalized.keySet());
        if (skillPaths.isEmpty()) {
            throw ApiException.badRequest("Skill 包缺少 SKILL.md");
        }
        if (skillPaths.size() > MAX_SKILLS) {
            throw ApiException.badRequest("Skill 包内的Skill数量超过 " + MAX_SKILLS);
        }
        // 根目录有 SKILL.md 时按单个Skill处理，其余文件都归它
        if (skillPaths.contains("SKILL.md")) {
            return List.of(buildSkill("", normalized, "SKILL.md"));
        }
        var wrapper = commonParentPrefix(skillPaths);
        var stripped = new LinkedHashMap<String, byte[]>();
        for (var entry : normalized.entrySet()) {
            if (wrapper.isEmpty()) {
                stripped.put(entry.getKey(), entry.getValue());
            } else if (entry.getKey().startsWith(wrapper)) {
                stripped.put(entry.getKey().substring(wrapper.length()), entry.getValue());
            }
        }
        var result = new ArrayList<ParsedSkill>();
        var strippedPaths = wrapper.isEmpty() ? skillPaths
            : findSkillMdPaths(stripped.keySet());
        for (var skillPath : strippedPaths) {
            var root = skillPath.contains("/")
                ? skillPath.substring(0, skillPath.lastIndexOf('/')) : "";
            result.add(buildSkill(root, stripped, skillPath));
        }
        return result;
    }

    private static ParsedSkill buildSkill(String root, Map<String, byte[]> entries,
        String skillPath) {
        var markdownBytes = entries.get(skillPath);
        if (markdownBytes == null) {
            throw ApiException.badRequest("Skill 包缺少 SKILL.md");
        }
        var markdown = new String(markdownBytes, StandardCharsets.UTF_8);
        var front = readFrontmatter(markdown);
        var heading = firstHeading(markdown);
        var folder = root.contains("/")
            ? root.substring(root.lastIndexOf('/') + 1) : root;
        var rawName = front.getOrDefault("name", "");
        var title = !rawName.isBlank() ? rawName
            : heading != null ? heading : !folder.isBlank() ? folder : "未命名Skill";
        var slug = toSlug(rawName.isBlank() ? title : rawName);
        if (slug.isBlank()) slug = "skill-" + UUID.randomUUID().toString().substring(0, 6);
        var description = front.getOrDefault("description", "");
        if (description.isBlank()) description = firstParagraph(markdown);
        var files = new ArrayList<WorkspaceSkill.FileEntry>();
        long size = markdownBytes.length;
        for (var entry : entries.entrySet()) {
            if (entry.getKey().equals(skillPath)) continue;
            if (!root.isEmpty() && !entry.getKey().startsWith(root + "/")) continue;
            var path = root.isEmpty() ? entry.getKey()
                : entry.getKey().substring(root.length() + 1);
            if (path.isBlank()) continue;
            size += entry.getValue().length;
            files.add(toFileEntry(path, entry.getValue()));
        }
        if (size > MAX_STORED_BYTES) {
            throw ApiException.badRequest("Skill「" + title + "」解压后超过 2MB");
        }
        files.sort(Comparator.comparing(WorkspaceSkill.FileEntry::getPath));
        return new ParsedSkill(title.trim(), slug, trimTo(description, 1000), markdown, files);
    }

    private static List<String> findSkillMdPaths(Set<String> paths) {
        var result = new ArrayList<String>();
        for (var path : paths) {
            if (path.equalsIgnoreCase("SKILL.md") || path.toUpperCase(Locale.ROOT)
                .endsWith("/SKILL.MD")) {
                result.add(path);
            }
        }
        result.sort(Comparator.comparingInt(path -> path.chars()
            .filter(ch -> ch == '/').sum()));
        return result;
    }

    private static String commonParentPrefix(List<String> skillPaths) {
        var parents = skillPaths.stream()
            .map(path -> path.contains("/") ? path.substring(0, path.lastIndexOf('/')) : "")
            .toList();
        if (parents.contains("")) return "";
        var prefix = parents.get(0);
        for (var parent : parents) {
            while (!prefix.isEmpty() && !parent.equals(prefix)
                && !parent.startsWith(prefix + "/")) {
                prefix = prefix.contains("/")
                    ? prefix.substring(0, prefix.lastIndexOf('/')) : "";
            }
            if (prefix.isEmpty()) return "";
        }
        return prefix.isEmpty() ? "" : prefix + "/";
    }

    public byte[] export(WorkspaceSkill skill) {
        var spec = skill.getSpec();
        try (var out = new ByteArrayOutputStream();
             var zip = new ZipOutputStream(out, StandardCharsets.UTF_8)) {
            zip.putNextEntry(new ZipEntry("SKILL.md"));
            zip.write((spec.getContent() == null ? "" : spec.getContent())
                .getBytes(StandardCharsets.UTF_8));
            zip.closeEntry();
            if (spec.getFiles() != null) {
                for (var file : spec.getFiles()) {
                    if (file.getPath() == null || "SKILL.md".equals(file.getPath())) continue;
                    zip.putNextEntry(new ZipEntry(file.getPath()));
                    var bytes = file.isText()
                        ? (file.getContent() == null ? "" : file.getContent())
                            .getBytes(StandardCharsets.UTF_8)
                        : Base64.getDecoder().decode(
                            file.getContent() == null ? "" : file.getContent());
                    zip.write(bytes);
                    zip.closeEntry();
                }
            }
            zip.finish();
            return out.toByteArray();
        } catch (IOException error) {
            throw new ApiException(org.springframework.http.HttpStatus.INTERNAL_SERVER_ERROR,
                "SKILL_EXPORT_FAILED", "Skill 包导出失败");
        }
    }

    private static byte[] readEntry(ZipInputStream zip, String path) throws IOException {
        var buffer = new ByteArrayOutputStream();
        var chunk = new byte[8192];
        long size = 0;
        int read;
        while ((read = zip.read(chunk)) > 0) {
            size += read;
            if (size > MAX_FILE_BYTES) {
                throw ApiException.badRequest("文件过大：" + path);
            }
            buffer.write(chunk, 0, read);
        }
        return buffer.toByteArray();
    }

    private static String normalizePath(String raw) {
        if (raw == null) return null;
        var path = raw.replace('\\', '/').trim();
        while (path.startsWith("/")) path = path.substring(1);
        if (path.isBlank() || path.endsWith("/")) return null;
        if (path.contains("../") || path.equals("..") || path.startsWith("..")) return null;
        if (path.length() > MAX_PATH_CHARS) return null;
        if (path.contains("__MACOSX/") || path.endsWith(".DS_Store")) return null;
        for (var ch : path.toCharArray()) {
            if (ch < 0x20) return null;
        }
        return path;
    }

    private static String commonPrefix(Set<String> paths) {
        String prefix = null;
        for (var path : paths) {
            var slash = path.indexOf('/');
            if (slash <= 0) return "";
            var head = path.substring(0, slash + 1);
            if (prefix == null) {
                prefix = head;
            } else if (!prefix.equals(head)) {
                return "";
            }
        }
        return prefix == null ? "" : prefix;
    }

    private static String findSkillMd(Set<String> paths) {
        String best = null;
        for (var path : paths) {
            if (!path.equalsIgnoreCase("SKILL.md") && !path.toUpperCase(Locale.ROOT)
                .endsWith("/SKILL.MD")) continue;
            if (best == null || path.chars().filter(ch -> ch == '/').count()
                < best.chars().filter(ch -> ch == '/').count()) {
                best = path;
            }
        }
        return best;
    }

    private static Map<String, String> readFrontmatter(String markdown) {
        var result = new LinkedHashMap<String, String>();
        if (markdown == null || !markdown.startsWith("---")) return result;
        var end = markdown.indexOf("\n---", 3);
        if (end < 0) return result;
        var block = markdown.substring(3, end);
        for (var line : block.split("\n")) {
            var colon = line.indexOf(':');
            if (colon <= 0) continue;
            var key = line.substring(0, colon).trim().toLowerCase(Locale.ROOT);
            var value = line.substring(colon + 1).trim();
            if ((value.startsWith("\"") && value.endsWith("\""))
                || (value.startsWith("'") && value.endsWith("'"))) {
                value = value.substring(1, value.length() - 1);
            }
            if (key.equals("name") || key.equals("description")) {
                result.put(key, value);
            }
        }
        return result;
    }

    private static String firstHeading(String markdown) {
        for (var line : markdown.split("\n")) {
            var trimmed = line.trim();
            if (trimmed.startsWith("# ")) return trimmed.substring(2).trim();
        }
        return null;
    }

    private static String firstParagraph(String markdown) {
        var inFront = false;
        for (var line : markdown.split("\n")) {
            var trimmed = line.trim();
            if (trimmed.equals("---")) {
                inFront = !inFront;
                continue;
            }
            if (inFront || trimmed.isEmpty() || trimmed.startsWith("#")) continue;
            return trimTo(trimmed, 200);
        }
        return "";
    }

    private static WorkspaceSkill.FileEntry toFileEntry(String path, byte[] bytes) {
        var entry = new WorkspaceSkill.FileEntry();
        entry.setPath(path);
        entry.setSize(bytes.length);
        var contentType = contentTypeOf(path);
        entry.setContentType(contentType);
        var text = isText(path, bytes);
        entry.setText(text);
        entry.setContent(text
            ? new String(bytes, StandardCharsets.UTF_8)
            : Base64.getEncoder().encodeToString(bytes));
        return entry;
    }

    private static boolean isText(String path, byte[] bytes) {
        var name = path.toLowerCase(Locale.ROOT);
        var dot = name.lastIndexOf('.');
        if (dot >= 0 && TEXT_EXTENSIONS.contains(name.substring(dot + 1))) return true;
        if (name.endsWith("dockerfile") || name.endsWith("makefile")) return true;
        try {
            StandardCharsets.UTF_8.newDecoder()
                .onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT)
                .decode(java.nio.ByteBuffer.wrap(bytes));
            return true;
        } catch (CharacterCodingException error) {
            return false;
        }
    }

    private static String contentTypeOf(String path) {
        var name = path.toLowerCase(Locale.ROOT);
        if (name.endsWith(".md")) return "text/markdown";
        if (name.endsWith(".txt")) return "text/plain";
        if (name.endsWith(".csv")) return "text/csv";
        if (name.endsWith(".json")) return "application/json";
        if (name.endsWith(".yaml") || name.endsWith(".yml")) return "text/yaml";
        if (name.endsWith(".py")) return "text/x-python";
        if (name.endsWith(".js") || name.endsWith(".mjs")) return "text/javascript";
        if (name.endsWith(".ts")) return "text/typescript";
        if (name.endsWith(".sh")) return "text/x-shellscript";
        if (name.endsWith(".png")) return "image/png";
        if (name.endsWith(".jpg") || name.endsWith(".jpeg")) return "image/jpeg";
        if (name.endsWith(".gif")) return "image/gif";
        if (name.endsWith(".svg")) return "image/svg+xml";
        if (name.endsWith(".pdf")) return "application/pdf";
        return "application/octet-stream";
    }

    private static String toSlug(String value) {
        return value == null ? "" : value.trim().toLowerCase(Locale.ROOT)
            .replaceAll("[^a-z0-9]+", "-")
            .replaceAll("^-+|-+$", "");
    }

    private static String trimTo(String value, int max) {
        var text = value == null ? "" : value.replaceAll("\\s+", " ").trim();
        return text.length() > max ? text.substring(0, max) : text;
    }
}
