from pydantic import Field, field_validator

from app.core.schemas import ApiModel


class SkillFileView(ApiModel):
    path: str = Field(description="Skill 包内相对文件路径")
    size: int = Field(description="文件大小（字节）")
    content_type: str = Field(description="文件 MIME 类型")
    text: bool = Field(description="是否为文本文件（false 表示 base64 编码的二进制）")
    content: str | None = Field(default=None, description="文件内容；includeFiles=false 时不返回")


class SkillSummaryView(ApiModel):
    name: str = Field(description="Skill 唯一标识（服务端生成）")
    title: str = Field(description="Skill 标题")
    slug: str = Field(description="Skill slug（目录名 / 唯一短名）")
    description: str | None = Field(default=None, description="Skill 说明")
    projects: list[str] = Field(description="关联项目的 name 列表")
    tags: list[str] = Field(description="标签列表")
    file_count: int = Field(description="包内文件数量")
    total_size: int = Field(description="包内文件总大小（字节）")
    source: str | None = Field(default=None, description="来源：BUILTIN / 用户导入")
    builtin: bool = Field(default=False, description="是否为内置技能（repo-wiki / archify，只读可见）")
    updated_at: str = Field(description="更新时间（ISO 8601）")


class SkillView(SkillSummaryView):
    content: str = Field(description="SKILL.md 正文")
    files: list[SkillFileView] = Field(description="包内文件列表")


class SkillUpsertRequest(ApiModel):
    title: str = Field(min_length=1, max_length=200, description="Skill 标题，必填，最长 200")
    slug: str = Field(min_length=1, max_length=64, description="Skill slug，必填，最长 64")
    description: str | None = Field(default=None, max_length=1000, description="Skill 说明，最长 1000")
    content: str | None = Field(default=None, max_length=200_000, description="SKILL.md 正文，最长 200000 字符")
    projects: list[str] | None = Field(default=None, max_length=200, description="关联项目的 name 列表")
    tags: list[str] | None = Field(default=None, max_length=20, description="标签列表，最多 20 个")
    owner: str | None = Field(default=None, max_length=64, description="保留字段，服务端以当前登录身份为准")

    @field_validator("title", "slug")
    @classmethod
    def strip_required(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("不能为空")
        return stripped


class SkillProjectsRequest(ApiModel):
    projects: list[str] | None = Field(default=None, description="关联项目的 name 列表；传 null 或空列表清空关联")


class SkillImportSkip(ApiModel):
    slug: str = Field(description="被跳过的 Skill slug")
    title: str = Field(description="被跳过的 Skill 标题")
    reason: str = Field(description="跳过原因")


class SkillImportResult(ApiModel):
    total: int = Field(description="ZIP 中发现的 Skill 总数")
    imported: list[SkillSummaryView] = Field(description="成功导入的 Skill 列表")
    skipped: list[SkillImportSkip] = Field(description="跳过的 Skill 及原因（同名未传 overwrite=true 等）")
