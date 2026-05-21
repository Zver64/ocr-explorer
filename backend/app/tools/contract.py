from dataclasses import dataclass

from typing import TypeAlias

from pydantic import BaseModel

SchemaModel: TypeAlias = type[BaseModel]


@dataclass(frozen=True)
class ToolDefinition:
    route: str
    operation_id: str
    summary: str
    description: str
    request_model: SchemaModel
    response_schema: dict


def normalize_base_path(value: str) -> str:
    path = value.strip()
    if not path:
        return ""
    return f"/{path.strip('/')}"


def build_tool_server_info(base_path: str, tools: list[ToolDefinition]) -> dict:
    return {
        "name": "Local Knowledge Assistant Search Tools",
        "openapi": f"{normalize_base_path(base_path)}/openapi.json",
        "tools": [tool.operation_id for tool in tools],
    }


def build_tool_openapi(
    base_url: str,
    base_path: str,
    tools: list[ToolDefinition],
    schema_models: list[SchemaModel],
) -> dict:
    normalized_base_path = normalize_base_path(base_path)
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Local Knowledge Assistant Search Tools",
            "version": "1.0.0",
            "description": (
                "Tools for listing and searching the locally indexed knowledge base "
                "by file name, path, content, and OCR text."
            ),
        },
        "servers": [{"url": f"{base_url.rstrip('/')}{normalized_base_path}"}],
        "paths": {
            tool.route: {
                "post": {
                    "operationId": tool.operation_id,
                    "summary": tool.summary,
                    "description": tool.description,
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": tool.request_model.model_json_schema(
                                    mode="validation", ref_template="#/components/schemas/{model}"
                                )
                            }
                        },
                    },
                    "responses": {
                        "200": {
                            "description": "Successful response.",
                            "content": {
                                "application/json": {"schema": tool.response_schema},
                            },
                        }
                    },
                }
            }
            for tool in tools
        },
        "components": {
            "schemas": {
                model.__name__: model.model_json_schema(
                    mode="serialization", ref_template="#/components/schemas/{model}"
                )
                for model in schema_models
            }
        },
    }
