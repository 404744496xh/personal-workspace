"""Swagger / OpenAPI JSON 解析与导入：按接口生成或同步项目下的请求。"""

import json
import re
from base64 import b64encode
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import ApiError
from app.modules.apis.models import ApiRequest
from app.modules.apis.schemas import (
    ApiRequestDocs,
    SwaggerImportRequest,
    SwaggerImportResponse,
)
from app.modules.projects.models import Project

MAX_SWAGGER_BYTES = 5 * 1024 * 1024
SWAGGER_FETCH_TIMEOUT = 20.0
SWAGGER_AUTH_TIMEOUT = 20.0
OPERATION_METHODS = ("get", "post", "put", "patch", "delete", "head", "options")
MAX_PARAMS = 50
MAX_BODY = 200_000
MAX_URL = 4096
MAX_DOC_FIELDS = 200
MAX_DOC_DEPTH = 5
MAX_DOC_DESCRIPTION = 8000
MAX_DOC_EXAMPLE = 8000
MAX_DOC_META = 1000
MAX_KV_DESCRIPTION = 4000
VARIABLE_PATTERN = re.compile(r"\{\{\s*([^{}\s]+)\s*\}\}")


@dataclass
class SwaggerOperation:
    method: str
    path: str
    title: str
    params: list[dict]
    headers: list[dict]
    body_type: str
    body: str
    form_fields: list[dict]
    group_name: str | None
    source_key: str
    docs: dict


class _Resolver:
    def __init__(self, doc: dict) -> None:
        self.doc = doc

    def resolve(self, node: Any) -> Any:
        seen = 0
        while isinstance(node, dict) and isinstance(node.get("$ref"), str):
            ref = node["$ref"]
            if not ref.startswith("#/"):
                return {}
            target: Any = self.doc
            for part in ref[2:].split("/"):
                part = part.replace("~1", "/").replace("~0", "~")
                if isinstance(target, dict):
                    target = target.get(part)
                elif isinstance(target, list):
                    try:
                        target = target[int(part)]
                    except (ValueError, IndexError):
                        return {}
                else:
                    return {}
                if target is None:
                    return {}
            node = target
            seen += 1
            if seen > 20:
                return {}
        return node


def _to_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(value, ensure_ascii=False)


def _sample_from_schema(
    schema: Any, resolver: _Resolver, depth: int = 0, seen: frozenset[str] = frozenset()
) -> Any:
    if depth > 8 or not isinstance(schema, dict):
        return None
    ref = schema.get("$ref") if isinstance(schema.get("$ref"), str) else None
    if ref:
        if ref in seen:
            return None
        seen = seen | {ref}
    resolved = resolver.resolve(schema)
    if not isinstance(resolved, dict):
        return None
    if "example" in resolved:
        return resolved["example"]
    if "default" in resolved:
        return resolved["default"]
    if isinstance(resolved.get("enum"), list) and resolved["enum"]:
        return resolved["enum"][0]
    for combinator in ("allOf", "oneOf", "anyOf"):
        options = resolved.get(combinator)
        if not isinstance(options, list) or not options:
            continue
        if combinator == "allOf":
            merged: dict[str, Any] = {}
            found_object = False
            for option in options:
                sample = _sample_from_schema(option, resolver, depth + 1, seen)
                if isinstance(sample, dict):
                    merged.update(sample)
                    found_object = True
            if found_object:
                return merged
        return _sample_from_schema(options[0], resolver, depth + 1, seen)
    schema_type = resolved.get("type")
    if isinstance(schema_type, list):
        non_null = [item for item in schema_type if item != "null"]
        schema_type = non_null[0] if non_null else None
    if schema_type == "object" or isinstance(resolved.get("properties"), dict):
        properties = resolved.get("properties")
        result: dict[str, Any] = {}
        if isinstance(properties, dict):
            for name, prop in properties.items():
                if not isinstance(name, str):
                    continue
                sample = _sample_from_schema(prop, resolver, depth + 1, seen)
                result[name] = sample if sample is not None else ""
        return result
    if schema_type == "array":
        items = resolved.get("items")
        if isinstance(items, dict):
            sample = _sample_from_schema(items, resolver, depth + 1, seen)
            return [sample] if sample not in (None, "") else []
        return []
    if schema_type == "string":
        fmt = resolved.get("format")
        if fmt == "date":
            return "2026-01-01"
        if fmt == "date-time":
            return "2026-01-01T00:00:00Z"
        return ""
    if schema_type in ("integer", "number"):
        return 0
    if schema_type == "boolean":
        return False
    return None


def _param_value(param: dict, resolver: _Resolver) -> str:
    if "example" in param and param.get("example") is not None:
        return _to_text(param["example"])[:8000]
    schema = param.get("schema")
    if not isinstance(schema, dict):
        schema = param
    sample = _sample_from_schema(schema, resolver)
    return _to_text(sample) if sample is not None else ""


def _media_sample(media: dict, resolver: _Resolver) -> Any:
    if "example" in media:
        return media["example"]
    examples = media.get("examples")
    if isinstance(examples, dict):
        for item in examples.values():
            resolved = resolver.resolve(item)
            if isinstance(resolved, dict) and "value" in resolved:
                return resolved["value"]
            if resolved is not None:
                return resolved
    schema = media.get("schema")
    if isinstance(schema, dict):
        return _sample_from_schema(schema, resolver)
    return None


def _path_part(value: str) -> str:
    if not value:
        return ""
    try:
        path = urlsplit(value).path
    except ValueError:
        path = value
    stripped = path.strip("/")
    return f"/{stripped}" if stripped else ""


def _base_path(doc: dict) -> str:
    if isinstance(doc.get("openapi"), str):
        servers = doc.get("servers")
        if isinstance(servers, list) and servers and isinstance(servers[0], dict):
            server = servers[0]
            raw = str(server.get("url") or "").strip()
            variables = server.get("variables")
            if isinstance(variables, dict):
                def replace(match: re.Match[str]) -> str:
                    variable = variables.get(match.group(1))
                    if isinstance(variable, dict):
                        return str(variable.get("default") or "")
                    return ""

                raw = re.sub(r"\{([^{}]+)\}", replace, raw)
            path = _path_part(raw)
            if path:
                return path
    base = str(doc.get("basePath") or "").strip()
    return _path_part(base)


def _join_path(base: str, path: str) -> str:
    raw = path.strip()
    stripped = raw.strip("/")
    trailing = bool(stripped) and raw.endswith("/")
    cleaned = f"/{stripped}{'/' if trailing else ''}" if stripped else "/"
    if not base:
        return cleaned
    if cleaned == "/":
        return base
    return f"{base.rstrip('/')}/{cleaned.lstrip('/')}"


def _collect_parameters(
    path_item: dict, operation: dict, resolver: _Resolver
) -> list[dict]:
    merged: dict[tuple[str, str], dict] = {}
    for raw in [*(path_item.get("parameters") or []), *(operation.get("parameters") or [])]:
        param = resolver.resolve(raw)
        if not isinstance(param, dict):
            continue
        location = str(param.get("in") or "").strip().lower()
        name = str(param.get("name") or "").strip()
        if not location or not name:
            continue
        merged[(location, name)] = param
    return list(merged.values())


def _clean_text(value: Any, limit: int = 2000) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if len(text) > limit:
        return text[:limit] + "…"
    return text


def _meta_text(resolved: dict, key: str) -> str:
    value = resolved.get(key)
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()[:MAX_DOC_META]
    return _to_text(value)[:MAX_DOC_META]


def _schema_enum(
    resolved: dict, raw: dict | None = None, resolver: _Resolver | None = None
) -> list[str]:
    source = resolved.get("enum")
    if not isinstance(source, list) and isinstance(raw, dict):
        source = raw.get("enum")
    if not isinstance(source, list) and resolver is not None:
        items = resolved.get("items")
        if isinstance(items, dict):
            item_resolved = resolver.resolve(items)
            if isinstance(item_resolved, dict):
                source = item_resolved.get("enum")
    if not isinstance(source, list):
        return []
    result: list[str] = []
    for item in source[:50]:
        if item is None:
            continue
        text = item if isinstance(item, str) else _to_text(item)
        if text:
            result.append(str(text)[:100])
    return result


def _example_text(
    resolved: dict, raw: dict | None = None, limit: int = MAX_DOC_META
) -> str:
    for source in (raw, resolved):
        if isinstance(source, dict) and source.get("example") is not None:
            return _to_text(source["example"])[:limit]
    examples = resolved.get("examples")
    if isinstance(examples, list) and examples:
        return _to_text(examples[0])[:limit]
    if isinstance(examples, dict) and examples:
        first = next(iter(examples.values()))
        if isinstance(first, dict) and "value" in first:
            first = first["value"]
        return _to_text(first)[:limit]
    return ""


def _type_label(schema: Any, resolver: _Resolver) -> str:
    if not isinstance(schema, dict):
        return ""
    ref = schema.get("$ref")
    if isinstance(ref, str):
        return ref.rsplit("/", 1)[-1][:64]
    resolved = resolver.resolve(schema)
    if not isinstance(resolved, dict):
        return ""
    for combinator in ("oneOf", "anyOf"):
        options = resolved.get(combinator)
        if isinstance(options, list) and options:
            labels = [_type_label(option, resolver) for option in options[:6]]
            text = " | ".join(dict.fromkeys(label for label in labels if label))
            if text:
                return text[:128]
    all_of = resolved.get("allOf")
    if isinstance(all_of, list) and all_of:
        labels = [_type_label(option, resolver) for option in all_of[:6]]
        unique = list(dict.fromkeys(label for label in labels if label))
        if unique and all(label not in ("object", "") for label in unique):
            return " & ".join(unique)[:128]
    schema_type = resolved.get("type")
    if isinstance(schema_type, list):
        non_null = [item for item in schema_type if isinstance(item, str) and item != "null"]
        schema_type = non_null[0] if non_null else None
    if isinstance(schema_type, str) and schema_type:
        text = schema_type
        if schema_type == "array":
            items = resolved.get("items")
            item_label = _type_label(items, resolver) if isinstance(items, dict) else ""
            if item_label:
                text = f"array<{item_label}>"
        elif schema_type == "object" and isinstance(resolved.get("additionalProperties"), dict):
            value_label = _type_label(resolved["additionalProperties"], resolver)
            if value_label:
                text = f"map<string, {value_label}>"
        fmt = resolved.get("format")
        if isinstance(fmt, str) and fmt.strip() and schema_type != "array":
            text = f"{text}({fmt.strip()})"
        return text[:128]
    if isinstance(resolved.get("properties"), dict):
        return "object"
    return ""


def _doc_param(param: dict, resolver: _Resolver) -> dict:
    schema: Any = param.get("schema") if isinstance(param.get("schema"), dict) else param
    resolved = resolver.resolve(schema) if isinstance(schema, dict) else {}
    if not isinstance(resolved, dict):
        resolved = {}
    type_label = _type_label(schema, resolver) or _type_label(resolved, resolver)
    return {
        "name": str(param.get("name") or "").strip()[:256],
        "location": str(param.get("in") or "").strip()[:32],
        "type": type_label[:128],
        "required": bool(param.get("required")),
        "description": _clean_text(param.get("description"), MAX_DOC_DESCRIPTION),
        "default": _meta_text(resolved, "default"),
        "enum": _schema_enum(resolved, param, resolver),
        "example": _example_text(resolved, param),
    }


def _doc_fields(schema: Any, resolver: _Resolver) -> list[dict]:
    result: list[dict] = []
    _collect_doc_fields(schema, resolver, "", 0, frozenset(), result)
    return result[:MAX_DOC_FIELDS]


def _collect_doc_fields(
    schema: Any,
    resolver: _Resolver,
    prefix: str,
    depth: int,
    seen: frozenset[str],
    out: list[dict],
) -> None:
    if len(out) >= MAX_DOC_FIELDS or depth > MAX_DOC_DEPTH or not isinstance(schema, dict):
        return
    ref = schema.get("$ref") if isinstance(schema.get("$ref"), str) else None
    if ref:
        if ref in seen:
            return
        seen = seen | {ref}
    resolved = resolver.resolve(schema)
    if not isinstance(resolved, dict):
        return
    schema_type = resolved.get("type")
    if isinstance(schema_type, list):
        non_null = [item for item in schema_type if item != "null"]
        schema_type = non_null[0] if non_null else None
    if schema_type == "array" or (
        isinstance(resolved.get("items"), dict) and not isinstance(resolved.get("properties"), dict)
    ):
        items = resolved.get("items")
        if isinstance(items, dict):
            _collect_doc_fields(
                items, resolver, f"{prefix}[]." if prefix else "[].", depth, seen, out
            )
        return
    properties = resolved.get("properties")
    if not isinstance(properties, dict):
        return
    required = {str(item) for item in (resolved.get("required") or [])}
    for name, prop in properties.items():
        if len(out) >= MAX_DOC_FIELDS:
            break
        if not isinstance(name, str):
            continue
        prop_schema = prop if isinstance(prop, dict) else {}
        prop_resolved = resolver.resolve(prop_schema) if prop_schema else {}
        if not isinstance(prop_resolved, dict):
            prop_resolved = {}
        field_name = f"{prefix}{name}"
        description = _clean_text(
            prop_schema.get("description") or prop_resolved.get("description"),
            MAX_DOC_DESCRIPTION,
        )
        out.append(
            {
                "name": field_name[:256],
                "type": _type_label(prop_schema, resolver)[:128],
                "required": name in required,
                "description": description,
                "default": _meta_text(prop_resolved, "default"),
                "enum": _schema_enum(prop_resolved, prop_schema, resolver),
                "example": _example_text(prop_resolved, prop_schema),
            }
        )
        if depth >= MAX_DOC_DEPTH:
            continue
        prop_type = prop_resolved.get("type")
        if isinstance(prop_type, list):
            non_null = [item for item in prop_type if item != "null"]
            prop_type = non_null[0] if non_null else None
        if isinstance(prop_resolved.get("properties"), dict):
            _collect_doc_fields(prop_schema, resolver, f"{field_name}.", depth + 1, seen, out)
        elif prop_type == "array" and isinstance(prop_resolved.get("items"), dict):
            _collect_doc_fields(
                prop_resolved["items"], resolver, f"{field_name}[].", depth + 1, seen, out
            )


def _doc_example(sample: Any, limit: int = MAX_DOC_EXAMPLE) -> str:
    if sample is None:
        return ""
    if isinstance(sample, str):
        text = sample
    else:
        try:
            text = json.dumps(sample, ensure_ascii=False, indent=2)
        except (TypeError, ValueError):
            text = _to_text(sample)
    text = text.strip()
    if len(text) > limit:
        text = text[:limit] + "…"
    return text


def _explicit_media_example(media: dict, resolver: _Resolver) -> Any:
    if "example" in media and media.get("example") is not None:
        return media["example"]
    examples = media.get("examples")
    if isinstance(examples, dict):
        for item in examples.values():
            resolved = resolver.resolve(item)
            if isinstance(resolved, dict) and "value" in resolved:
                return resolved["value"]
            if resolved is not None:
                return resolved
    return None


def _swagger2_mime(operation: dict, doc: dict, key: str) -> str:
    for source in (operation.get(key), doc.get(key)):
        if isinstance(source, list):
            for item in source:
                if isinstance(item, str) and item.strip():
                    return item.strip()[:128]
        elif isinstance(source, str) and source.strip():
            return source.strip()[:128]
    return ""


def _media_doc_example(media: dict, resolver: _Resolver) -> str:
    sample = _explicit_media_example(media, resolver)
    schema = media.get("schema")
    if sample is None and isinstance(schema, dict):
        resolved = resolver.resolve(schema)
        if isinstance(resolved, dict):
            if resolved.get("example") is not None:
                sample = resolved["example"]
            elif resolved.get("default") is not None:
                sample = resolved["default"]
    if sample is None and isinstance(schema, dict):
        sample = _sample_from_schema(schema, resolver)
    return _doc_example(sample)


def _swagger2_body_example(body_param: dict, resolver: _Resolver) -> str:
    if body_param.get("example") is not None:
        return _doc_example(body_param["example"])
    schema = body_param.get("schema")
    if not isinstance(schema, dict):
        return ""
    resolved = resolver.resolve(schema)
    if isinstance(resolved, dict):
        if resolved.get("example") is not None:
            return _doc_example(resolved["example"])
        if resolved.get("default") is not None:
            return _doc_example(resolved["default"])
    return _doc_example(_sample_from_schema(schema, resolver))


def _build_docs(
    operation: dict,
    doc: dict,
    resolver: _Resolver,
    raw_params: list[dict],
    body_type: str,
    body_param: dict | None,
) -> dict:
    description = _clean_text(operation.get("description"), MAX_DOC_DESCRIPTION)
    parameters: list[dict] = []
    for param in raw_params:
        location = str(param.get("in") or "").strip().lower()
        if location in ("query", "path", "header", "cookie"):
            parameters.append(_doc_param(param, resolver))
        if len(parameters) >= MAX_DOC_FIELDS:
            break
    body_doc: dict | None = None
    request_body = resolver.resolve(operation.get("requestBody"))
    if body_type == "form-data":
        content_type = "multipart/form-data"
        body_description = ""
        body_example = ""
        fields: list[dict] = []
        if isinstance(request_body, dict):
            body_description = _clean_text(
                request_body.get("description"), MAX_DOC_DESCRIPTION
            )
            content = request_body.get("content")
            if isinstance(content, dict) and content:
                preferred = next(
                    (
                        key
                        for key in ("multipart/form-data", "application/x-www-form-urlencoded")
                        if key in content
                    ),
                    next(iter(content)),
                )
                media = content.get(preferred)
                if isinstance(media, dict):
                    content_type = preferred[:128]
                    fields = _doc_fields(media.get("schema"), resolver)
                    body_example = _media_doc_example(media, resolver)
        if not fields:
            for param in raw_params:
                if len(fields) >= MAX_DOC_FIELDS:
                    break
                if str(param.get("in") or "").strip().lower() != "formdata":
                    continue
                schema: Any = param.get("schema") if isinstance(param.get("schema"), dict) else param
                resolved = resolver.resolve(schema) if isinstance(schema, dict) else {}
                if not isinstance(resolved, dict):
                    resolved = {}
                is_file = str(resolved.get("format") or "").lower() == "binary" or (
                    str(resolved.get("type") or "").lower() == "file"
                )
                fields.append(
                    {
                        "name": str(param.get("name") or "").strip()[:256],
                        "type": "file" if is_file else (_type_label(schema, resolver) or "")[:128],
                        "required": bool(param.get("required")),
                        "description": _clean_text(
                            param.get("description"), MAX_DOC_DESCRIPTION
                        ),
                        "default": _meta_text(resolved, "default"),
                        "enum": _schema_enum(resolved, param, resolver),
                        "example": _example_text(resolved, param),
                    }
                )
        if body_description or fields or body_example:
            body_doc = {
                "content_type": content_type,
                "description": body_description,
                "example": body_example,
                "fields": fields[:MAX_DOC_FIELDS],
            }
    elif body_type in ("json", "text"):
        content_type = "application/json" if body_type == "json" else "text/plain"
        body_description = ""
        body_example = ""
        fields = []
        if isinstance(request_body, dict):
            body_description = _clean_text(
                request_body.get("description"), MAX_DOC_DESCRIPTION
            )
            content = request_body.get("content")
            if isinstance(content, dict) and content:
                preferred = "application/json" if body_type == "json" else "text/plain"
                if preferred in content:
                    media_key = preferred
                elif body_type == "json":
                    media_key = next(
                        (key for key in content if "json" in key.lower()), next(iter(content))
                    )
                else:
                    media_key = next(iter(content))
                media = content.get(media_key)
                if isinstance(media, dict):
                    content_type = media_key[:128]
                    fields = _doc_fields(media.get("schema"), resolver)
                    body_example = _media_doc_example(media, resolver)
        elif body_param is not None:
            body_description = _clean_text(
                body_param.get("description"), MAX_DOC_DESCRIPTION
            )
            schema = body_param.get("schema")
            fields = _doc_fields(schema, resolver) if isinstance(schema, dict) else []
            content_type = _swagger2_mime(operation, doc, "consumes") or content_type
            body_example = _swagger2_body_example(body_param, resolver)
        if body_description or fields or body_example:
            body_doc = {
                "content_type": content_type,
                "description": body_description,
                "example": body_example,
                "fields": fields[:MAX_DOC_FIELDS],
            }
    responses: list[dict] = []
    raw_responses = operation.get("responses")
    if isinstance(raw_responses, dict):
        default_content_type = _swagger2_mime(operation, doc, "produces")
        for status, raw_response in raw_responses.items():
            if len(responses) >= 12:
                break
            response = resolver.resolve(raw_response)
            if not isinstance(response, dict):
                continue
            response_description = _clean_text(
                response.get("description"), MAX_DOC_DESCRIPTION
            )
            content_type = ""
            fields = []
            example = ""
            content = response.get("content")
            if isinstance(content, dict) and content:
                media_key = (
                    "application/json" if "application/json" in content else next(iter(content))
                )
                media = content.get(media_key)
                if isinstance(media, dict):
                    content_type = media_key[:128]
                    fields = _doc_fields(media.get("schema"), resolver)
                    example = _media_doc_example(media, resolver)
            else:
                schema = response.get("schema")
                if isinstance(schema, dict):
                    fields = _doc_fields(schema, resolver)
                    content_type = default_content_type
                examples = response.get("examples")
                if isinstance(examples, dict) and examples:
                    example_key = next(iter(examples))
                    content_type = content_type or str(example_key)[:128]
                    example = _doc_example(examples[example_key])
                elif isinstance(schema, dict):
                    resolved_response_schema = resolver.resolve(schema)
                    sample = None
                    if isinstance(resolved_response_schema, dict):
                        sample = resolved_response_schema.get("example")
                        if sample is None:
                            sample = resolved_response_schema.get("default")
                    if sample is None:
                        sample = _sample_from_schema(schema, resolver)
                    example = _doc_example(sample)
            if response_description or fields or example:
                responses.append(
                    {
                        "status": str(status).strip()[:32],
                        "description": response_description,
                        "content_type": content_type,
                        "example": example,
                        "fields": fields[:MAX_DOC_FIELDS],
                    }
                )
    return ApiRequestDocs(
        description=description,
        parameters=parameters,
        body=body_doc,
        responses=responses,
    ).model_dump()


def _form_fields_from_schema(schema: Any, resolver: _Resolver) -> list[dict]:
    resolved = resolver.resolve(schema) if isinstance(schema, dict) else {}
    if not isinstance(resolved, dict):
        return []
    properties = resolved.get("properties")
    if not isinstance(properties, dict):
        return []
    required = {str(item) for item in (resolved.get("required") or [])}
    fields: list[dict] = []
    for name, prop in properties.items():
        if not isinstance(name, str):
            continue
        prop_resolved = resolver.resolve(prop) if isinstance(prop, dict) else {}
        if not isinstance(prop_resolved, dict):
            prop_resolved = {}
        is_file = str(prop_resolved.get("format") or "").lower() == "binary"
        sample = None if is_file else _sample_from_schema(prop_resolved, resolver)
        value = "" if is_file or sample is None else _to_text(sample)[:8000]
        description = _clean_text(
            (prop.get("description") if isinstance(prop, dict) else "")
            or prop_resolved.get("description"),
            MAX_KV_DESCRIPTION,
        )
        fields.append(
            {
                "key": name[:256],
                "value": value,
                "enabled": name in required,
                "kind": "file" if is_file else "text",
                "description": description,
            }
        )
        if len(fields) >= MAX_PARAMS:
            break
    return fields


def _extract_body(
    operation: dict,
    body_param: dict | None,
    form_params: list[dict],
    resolver: _Resolver,
) -> tuple[str, str, list[dict]]:
    if form_params:
        return "form-data", "", form_params
    body_schema: Any = None
    if body_param is not None and isinstance(body_param.get("schema"), dict):
        body_schema = body_param["schema"]
    if body_schema is not None:
        sample = _sample_from_schema(body_schema, resolver)
        return (
            "json",
            json.dumps(sample if sample is not None else {}, ensure_ascii=False, indent=2),
            [],
        )
    request_body = resolver.resolve(operation.get("requestBody"))
    if not isinstance(request_body, dict):
        return "none", "", []
    content = request_body.get("content")
    if not isinstance(content, dict):
        return "none", "", []
    multipart = content.get("multipart/form-data")
    if isinstance(multipart, dict):
        fields = _form_fields_from_schema(multipart.get("schema"), resolver)
        if fields:
            return "form-data", "", fields
    json_key = "application/json" if "application/json" in content else next(
        (key for key in content if "json" in key.lower()), None
    )
    if json_key:
        media = content.get(json_key)
        sample = _media_sample(media, resolver) if isinstance(media, dict) else None
        payload = json.dumps(sample if sample is not None else {}, ensure_ascii=False, indent=2)
        return "json", payload, []
    if isinstance(content.get("text/plain"), dict):
        sample = _media_sample(content["text/plain"], resolver)
        if sample is None:
            return "text", "", []
        return (
            "text",
            sample if isinstance(sample, str) else json.dumps(sample, ensure_ascii=False),
            [],
        )
    return "none", "", []


def parse_swagger(doc: dict) -> list[SwaggerOperation]:
    paths = doc.get("paths")
    if not isinstance(paths, dict):
        raise ApiError.bad_request("不是有效的 Swagger / OpenAPI 文档（缺少 paths）")
    resolver = _Resolver(doc)
    base = _base_path(doc)
    operations: list[SwaggerOperation] = []
    for raw_path, raw_item in paths.items():
        if not isinstance(raw_path, str):
            continue
        path_item = resolver.resolve(raw_item)
        if not isinstance(path_item, dict):
            continue
        for method_key, raw_operation in path_item.items():
            method = str(method_key).lower()
            if method not in OPERATION_METHODS:
                continue
            operation = resolver.resolve(raw_operation)
            if not isinstance(operation, dict):
                continue
            params: list[dict] = []
            headers: list[dict] = []
            form_params: list[dict] = []
            body_param: dict | None = None
            raw_params = _collect_parameters(path_item, operation, resolver)
            for param in raw_params:
                location = str(param.get("in") or "").lower()
                name = str(param.get("name") or "").strip()
                description = _clean_text(param.get("description"), MAX_KV_DESCRIPTION)
                if location == "query" and len(params) < MAX_PARAMS:
                    params.append(
                        {
                            "key": name[:256],
                            "value": _param_value(param, resolver),
                            "enabled": bool(param.get("required")),
                            "description": description,
                        }
                    )
                elif location == "header" and len(headers) < MAX_PARAMS:
                    headers.append(
                        {
                            "key": name[:256],
                            "value": _param_value(param, resolver),
                            "enabled": bool(param.get("required")),
                            "description": description,
                        }
                    )
                elif location == "formdata" and len(form_params) < MAX_PARAMS:
                    is_file = str(param.get("type") or "").lower() == "file" or (
                        str(param.get("format") or "").lower() == "binary"
                    )
                    form_params.append(
                        {
                            "key": name[:256],
                            "value": "" if is_file else _param_value(param, resolver),
                            "enabled": bool(param.get("required")),
                            "kind": "file" if is_file else "text",
                            "description": description,
                        }
                    )
                elif location == "body":
                    body_param = param
            body_type, body, form_fields = _extract_body(
                operation, body_param, form_params, resolver
            )
            docs = _build_docs(
                operation, doc, resolver, raw_params, body_type, body_param
            )
            full_path = _join_path(base, raw_path)[:MAX_URL]
            title = str(
                operation.get("summary") or operation.get("operationId") or ""
            ).strip()
            if not title:
                title = f"{method.upper()} {raw_path}"
            tags = operation.get("tags")
            group_name = next(
                (
                    str(item).strip()[:32]
                    for item in (tags if isinstance(tags, list) else [])
                    if isinstance(item, str) and str(item).strip()
                ),
                None,
            )
            op = SwaggerOperation(
                method=method.upper(),
                path=full_path,
                title=title[:200],
                params=params,
                headers=headers,
                body_type=body_type,
                body=body[:MAX_BODY],
                form_fields=form_fields,
                group_name=group_name,
                source_key=f"{method.upper()} {full_path}"[:255],
                docs=docs,
            )
            operations.append(op)
    if not operations:
        raise ApiError.bad_request("Swagger 文档里没有可导入的接口")
    return operations


def _validate_http_url(value: str, label: str = "Swagger 地址") -> None:
    try:
        parts = urlsplit(value)
        _ = parts.port
    except ValueError as error:
        raise ApiError.bad_request(f"{label}格式不正确") from error
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        raise ApiError.bad_request(f"{label}需以 http:// 或 https:// 开头")


def _environment_variables(environment: dict) -> dict[str, str]:
    variables: dict[str, str] = {}
    base_url = str(environment.get("url") or "").strip().rstrip("/")
    if base_url:
        variables["baseUrl"] = base_url
    for item in environment.get("variables") or []:
        if isinstance(item, dict):
            key = str(item.get("key") or "").strip()
            if key:
                variables[key] = str(item.get("value") or "")
    return variables


def _resolve_text(text: str, variables: dict[str, str], label: str) -> str:
    missing: list[str] = []

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in variables:
            return variables[key]
        if key not in missing:
            missing.append(key)
        return match.group(0)

    result = VARIABLE_PATTERN.sub(replace, text)
    if missing:
        names = "、".join(missing)
        raise ApiError.bad_request(f"{label}缺少环境变量：{names}")
    return result


def _resolve_environment_url(raw: str, variables: dict[str, str], label: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    if text.startswith("/"):
        base = variables.get("baseUrl", "")
        if not base:
            raise ApiError.bad_request("环境未配置 URL，无法解析自动登录地址")
        resolved = _resolve_text(text, variables, label)
        return f"{base.rstrip('/')}/{resolved.lstrip('/')}"
    return _resolve_text(text, variables, label)


def _response_detail(response: httpx.Response) -> str:
    raw = (response.text or "").strip()
    if not raw:
        return ""
    try:
        parsed = response.json()
    except ValueError:
        return raw[:200]
    if isinstance(parsed, dict):
        for key in ("detail", "message", "error"):
            value = parsed.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()[:200]
    return raw[:200]


def _value_at_path(data: Any, path: str) -> str:
    current: Any = data
    for part in [item.strip() for item in path.split(".") if item.strip()]:
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                return ""
        else:
            return ""
        if current is None:
            return ""
    if isinstance(current, str):
        return current.strip()
    if isinstance(current, (int, float)):
        return str(current)
    return ""


async def _auto_login_token(
    auto: dict, variables: dict[str, str]
) -> str:
    login_url_raw = str(auto.get("loginUrl") or "").strip()
    if not login_url_raw:
        raise ApiError.bad_request("环境已启用自动登录，但未配置登录地址")
    login_url = _resolve_environment_url(login_url_raw, variables, "自动登录地址")
    _validate_http_url(login_url, "自动登录地址")
    login_body = _resolve_text(
        str(auto.get("loginBody") or ""), variables, "自动登录请求体"
    ).strip()
    headers = {"Accept": "application/json, text/plain, */*"}
    content: str | None = None
    if login_body:
        headers["Content-Type"] = "application/json"
        content = login_body
    timeout = httpx.Timeout(SWAGGER_AUTH_TIMEOUT, connect=10.0)
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            response = await client.post(login_url, content=content, headers=headers)
    except httpx.TimeoutException as error:
        raise ApiError(
            504, "SWAGGER_AUTH_TIMEOUT", "自动获取 Swagger 访问 Token 超时"
        ) from error
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as error:
        message = str(error) or error.__class__.__name__
        raise ApiError(
            502, "SWAGGER_AUTH_FAILED", f"自动获取 Swagger 访问 Token 失败：{message}"
        ) from error
    if response.status_code < 200 or response.status_code >= 300:
        detail = _response_detail(response)
        suffix = f"：{detail}" if detail else ""
        raise ApiError(
            502,
            "SWAGGER_AUTH_FAILED",
            f"自动获取 Swagger 访问 Token 失败（HTTP {response.status_code}）{suffix}",
        )
    try:
        payload = response.json()
    except ValueError as error:
        raise ApiError(502, "SWAGGER_AUTH_FAILED", "自动登录响应不是 JSON") from error
    token_path = str(auto.get("tokenPath") or "access").strip() or "access"
    token = _value_at_path(payload, token_path)
    if not token:
        raise ApiError(502, "SWAGGER_AUTH_FAILED", f"自动登录响应缺少 {token_path}")
    return token


async def _environment_auth(
    environment: dict | None,
) -> tuple[dict[str, str], dict[str, str]]:
    """按项目环境默认鉴权生成拉取 Swagger 的请求头与查询参数。"""
    if not environment:
        return {}, {}
    auth = environment.get("auth")
    if not isinstance(auth, dict):
        return {}, {}
    auth_type = str(auth.get("type") or "none").strip().lower()
    if auth_type in ("", "none"):
        return {}, {}
    variables = _environment_variables(environment)
    if auth_type == "bearer":
        auto = auth.get("autoLogin")
        if isinstance(auto, dict) and auto.get("enabled") is True:
            token = await _auto_login_token(auto, variables)
        else:
            token = _resolve_text(
                str(auth.get("token") or ""), variables, "Bearer Token"
            ).strip()
        if not token:
            raise ApiError.bad_request("环境已启用 Bearer 鉴权，但未配置 Token 或自动登录")
        return {"Authorization": f"Bearer {token}"}, {}
    if auth_type == "basic":
        username = _resolve_text(
            str(auth.get("username") or ""), variables, "Basic 用户名"
        )
        password = _resolve_text(
            str(auth.get("password") or ""), variables, "Basic 密码"
        )
        if not username and not password:
            raise ApiError.bad_request("环境已启用 Basic 鉴权，但未配置用户名和密码")
        encoded = b64encode(f"{username}:{password}".encode()).decode("ascii")
        return {"Authorization": f"Basic {encoded}"}, {}
    if auth_type == "apikey":
        key = _resolve_text(
            str(auth.get("key") or ""), variables, "API Key 名称"
        ).strip()
        value = _resolve_text(str(auth.get("value") or ""), variables, "API Key 值")
        if not key:
            raise ApiError.bad_request("环境已启用 API Key 鉴权，但未配置 Key 名称")
        location = str(auth.get("location") or "header").strip().lower()
        if location == "query":
            return {}, {key: value}
        return {key: value}, {}
    return {}, {}


def _match_environment(environments: list[dict], source_url: str) -> dict | None:
    for environment in environments:
        base = str(environment.get("url") or "").strip().rstrip("/")
        if base and (
            source_url == base
            or source_url.startswith(f"{base}/")
            or source_url.startswith(f"{base}?")
        ):
            return environment
    return None


async def _fetch_text(
    url: str,
    headers: dict[str, str] | None = None,
    params: dict[str, str] | None = None,
) -> str:
    _validate_http_url(url)
    timeout = httpx.Timeout(SWAGGER_FETCH_TIMEOUT, connect=10.0)
    request_headers = {
        "Accept": (
            "application/json, application/vnd.oai.openapi+json, "
            "application/vnd.oai.openapi, text/plain, */*"
        )
    }
    if headers:
        request_headers.update(headers)
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            async with client.stream(
                "GET", url, headers=request_headers, params=params or None
            ) as response:
                if response.status_code >= 400:
                    hint = ""
                    if response.status_code in (401, 403):
                        hint = "，请检查项目环境的默认鉴权与自动登录配置"
                    raise ApiError(
                        502,
                        "SWAGGER_FETCH_FAILED",
                        f"拉取 Swagger 失败：HTTP {response.status_code}{hint}",
                    )
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > MAX_SWAGGER_BYTES:
                        raise ApiError.bad_request("Swagger 文档超过 5MB 上限")
                    chunks.append(chunk)
                raw = b"".join(chunks)
                encoding = response.encoding or "utf-8"
                try:
                    return raw.decode(encoding, errors="replace")
                except LookupError:
                    return raw.decode("utf-8", errors="replace")
    except ApiError:
        raise
    except httpx.TimeoutException as error:
        raise ApiError(504, "SWAGGER_TIMEOUT", "拉取 Swagger 超时") from error
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as error:
        message = str(error) or error.__class__.__name__
        raise ApiError(502, "SWAGGER_FETCH_FAILED", f"拉取 Swagger 失败：{message}") from error


async def _load_document(
    payload: SwaggerImportRequest,
    environments: list[dict],
    environment: dict | None,
) -> tuple[dict, str | None]:
    content = (payload.content or "").strip()
    source_url = payload.source_url
    if content:
        text = content
    else:
        if not source_url:
            raise ApiError.bad_request("请填写 Swagger 地址或上传 JSON 文件")
        target_environment = environment or _match_environment(environments, source_url)
        headers, params = await _environment_auth(target_environment)
        text = await _fetch_text(source_url, headers=headers, params=params)
    try:
        doc = json.loads(text.lstrip("\ufeff"))
    except ValueError as error:
        raise ApiError.bad_request("Swagger 文档需为 JSON 格式（暂不支持 YAML）") from error
    if not isinstance(doc, dict):
        raise ApiError.bad_request("Swagger 文档格式不正确")
    return doc, source_url


def _default_environment(project: Project) -> str | None:
    envs = project.environments if isinstance(project.environments, list) else []
    for item in envs:
        if isinstance(item, dict) and item.get("name") and str(item.get("url") or "").strip():
            return str(item["name"])
    return None


def _same_swagger_spec(row: ApiRequest, op: SwaggerOperation) -> bool:
    """判断已导入接口的规格字段是否与文档完全一致；一致时同步不改写也不刷新时间。"""
    return (
        row.title == op.title
        and (row.method or "") == op.method
        and (row.url or "") == op.path
        and row.group_name == op.group_name
        and (row.params or []) == op.params
        and (row.headers or []) == op.headers
        and (row.body_type or "none") == op.body_type
        and (row.body or "") == op.body
        and (row.form_fields or []) == op.form_fields
        and (row.docs or {}) == op.docs
    )


async def import_swagger(
    session: AsyncSession, owner: str, payload: SwaggerImportRequest
) -> SwaggerImportResponse:
    project = await session.scalar(
        select(Project).where(Project.owner == owner, Project.name == payload.project)
    )
    if project is None:
        raise ApiError.not_found()
    environments = [
        item
        for item in (project.environments or [])
        if isinstance(item, dict) and str(item.get("name") or "").strip()
    ]
    selected_environment: dict | None = None
    if payload.environment:
        selected_environment = next(
            (
                item
                for item in environments
                if str(item.get("name") or "").strip() == payload.environment
            ),
            None,
        )
        if selected_environment is None:
            raise ApiError.bad_request(f"所选环境不存在：{payload.environment}")
    doc, source_url = await _load_document(
        payload, environments, selected_environment
    )
    operations = parse_swagger(doc)
    # 保留同步地址：优先保存用户原始输入（可含相对路径），旧客户端只传解析后的地址
    if payload.swagger_url is not None:
        project.swagger_url = payload.swagger_url
    elif source_url:
        project.swagger_url = source_url
    existing = list(
        await session.scalars(
            select(ApiRequest).where(
                ApiRequest.owner == owner,
                ApiRequest.project == project.name,
                ApiRequest.source == "SWAGGER",
            )
        )
    )
    existing_by_key = {
        row.source_key: row for row in existing if row.source_key
    }
    env_names = {
        str(item.get("name") or "").strip()
        for item in environments
        if str(item.get("name") or "").strip()
    }
    default_env = payload.environment or _default_environment(project)
    created = 0
    updated = 0
    skipped = 0
    created_names: list[str] = []
    updated_names: list[str] = []
    removed_names: list[str] = []
    seen_keys = {op.source_key for op in operations}
    for index, op in enumerate(operations):
        row = existing_by_key.get(op.source_key)
        if row is not None:
            if not payload.sync:
                skipped += 1
                continue
            next_environment = row.environment
            if row.environment and row.environment not in env_names:
                next_environment = default_env
            spec_changed = not _same_swagger_spec(row, op)
            env_changed = next_environment != row.environment
            if not spec_changed and not env_changed:
                # 仅同步地址或文档顺序变化不算接口内容更新，静默保存即可
                if source_url and row.source_url != source_url:
                    row.source_url = source_url
                if row.source_order != index:
                    row.source_order = index
                skipped += 1
                continue
            row.title = op.title
            row.method = op.method
            row.url = op.path
            row.group_name = op.group_name
            row.params = [dict(item) for item in op.params]
            row.headers = [dict(item) for item in op.headers]
            row.body_type = op.body_type
            row.body = op.body
            row.form_fields = [dict(item) for item in op.form_fields]
            row.docs = op.docs
            row.environment = next_environment
            row.source_order = index
            if source_url:
                row.source_url = source_url
            row.updated_at = utcnow()
            updated += 1
            updated_names.append(row.name)
            continue
        new_row = ApiRequest(
            name=str(uuid4()),
            owner=owner,
            title=op.title,
            project=project.name,
            group_name=op.group_name,
            environment=default_env,
            method=op.method,
            url=op.path,
            params=[dict(item) for item in op.params],
            headers=[dict(item) for item in op.headers],
            body_type=op.body_type,
            body=op.body,
            form_fields=[dict(item) for item in op.form_fields],
            auth={"type": "environment"},
            docs=op.docs,
            source="SWAGGER",
            source_key=op.source_key,
            source_order=index,
            source_url=source_url,
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        session.add(new_row)
        existing_by_key[op.source_key] = new_row
        created += 1
        created_names.append(new_row.name)
    if payload.sync:
        # 同步以文档为准：清理文档中已删除的 Swagger 导入记录，手动创建的请求不在此列
        for row in existing:
            if row.source_key in seen_keys:
                continue
            removed_names.append(row.name)
            await session.delete(row)
    await session.commit()
    return SwaggerImportResponse(
        source_url=source_url,
        total=len(operations),
        created=created,
        updated=updated,
        skipped=skipped,
        removed=len(removed_names),
        removed_names=removed_names,
        created_names=created_names,
        updated_names=updated_names,
    )
