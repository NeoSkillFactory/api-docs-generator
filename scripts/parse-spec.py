#!/usr/bin/env python3
"""Parse OpenAPI 3.x / Swagger 2.0 specs into a normalized JSON intermediate representation."""

import argparse
import json
import os
import sys
import copy

try:
    import yaml
except ImportError:
    print("Error: pyyaml is required. Install with: pip install pyyaml", file=sys.stderr)
    sys.exit(1)


def load_spec(path):
    """Load a spec file as YAML or JSON."""
    with open(path, "r") as f:
        content = f.read()
    if path.endswith((".yaml", ".yml")):
        return yaml.safe_load(content)
    return json.loads(content)


def resolve_refs(spec, root=None):
    """Recursively resolve $ref pointers within the spec."""
    if root is None:
        root = spec
    if isinstance(spec, dict):
        if "$ref" in spec and len(spec) == 1:
            ref_path = spec["$ref"]
            if ref_path.startswith("#/"):
                parts = ref_path[2:].split("/")
                resolved = root
                for part in parts:
                    part = part.replace("~1", "/").replace("~0", "~")
                    if isinstance(resolved, dict):
                        resolved = resolved.get(part, {})
                    else:
                        return spec
                return resolve_refs(copy.deepcopy(resolved), root)
            return spec
        return {k: resolve_refs(v, root) for k, v in spec.items()}
    if isinstance(spec, list):
        return [resolve_refs(item, root) for item in spec]
    return spec


def generate_example(schema):
    """Generate a synthetic example value from a JSON schema."""
    if not isinstance(schema, dict):
        return None
    if "example" in schema:
        return schema["example"]
    if "default" in schema:
        return schema["default"]
    if "enum" in schema:
        return schema["enum"][0]

    schema_type = schema.get("type", "object")
    if isinstance(schema_type, list):
        schema_type = schema_type[0] if schema_type else "string"

    if schema_type == "string":
        fmt = schema.get("format", "")
        if fmt == "date":
            return "2026-01-15"
        if fmt == "date-time":
            return "2026-01-15T10:30:00Z"
        if fmt == "email":
            return "user@example.com"
        if fmt == "uri" or fmt == "url":
            return "https://example.com"
        if fmt == "uuid":
            return "550e8400-e29b-41d4-a716-446655440000"
        return "string"
    if schema_type == "integer":
        return schema.get("minimum", 0)
    if schema_type == "number":
        return schema.get("minimum", 0.0)
    if schema_type == "boolean":
        return True
    if schema_type == "array":
        items = schema.get("items", {})
        item_example = generate_example(items)
        return [item_example] if item_example is not None else []
    if schema_type == "object":
        props = schema.get("properties", {})
        result = {}
        for name, prop_schema in props.items():
            result[name] = generate_example(prop_schema)
        return result if result else {}

    # Handle oneOf/anyOf - use first variant
    for key in ("oneOf", "anyOf"):
        if key in schema and schema[key]:
            return generate_example(schema[key][0])
    # Handle allOf - merge
    if "allOf" in schema:
        merged = {}
        for sub in schema["allOf"]:
            ex = generate_example(sub)
            if isinstance(ex, dict):
                merged.update(ex)
        return merged if merged else {}

    return "string"


def extract_schema_with_example(schema_obj):
    """Extract schema and ensure it has an example."""
    if not schema_obj or not isinstance(schema_obj, dict):
        return {}, None
    schema = schema_obj
    example = schema.get("example")
    if example is None:
        example = generate_example(schema)
    return schema, example


def convert_swagger2(spec):
    """Convert Swagger 2.0 spec to OpenAPI 3.x-like structure."""
    host = spec.get("host", "localhost")
    base_path = spec.get("basePath", "/")
    schemes = spec.get("schemes", ["https"])
    scheme = schemes[0] if schemes else "https"
    server_url = f"{scheme}://{host}{base_path}".rstrip("/")

    converted = {
        "openapi": "3.0.0",
        "info": spec.get("info", {"title": "API", "version": "1.0.0"}),
        "servers": [{"url": server_url}],
        "paths": spec.get("paths", {}),
        "components": {
            "schemas": spec.get("definitions", {}),
            "securityDefinitions": spec.get("securityDefinitions", {}),
        },
        "tags": spec.get("tags", []),
        "security": spec.get("security", []),
    }

    # Convert security definitions to components.securitySchemes
    sec_defs = spec.get("securityDefinitions", {})
    security_schemes = {}
    for name, defn in sec_defs.items():
        sec_type = defn.get("type", "")
        if sec_type == "apiKey":
            security_schemes[name] = {
                "type": "apiKey",
                "name": defn.get("name", ""),
                "in": defn.get("in", "header"),
            }
        elif sec_type == "basic":
            security_schemes[name] = {"type": "http", "scheme": "basic"}
        elif sec_type == "oauth2":
            security_schemes[name] = {
                "type": "oauth2",
                "flows": {"implicit": {"authorizationUrl": defn.get("authorizationUrl", ""), "scopes": defn.get("scopes", {})}},
            }
    converted["components"]["securitySchemes"] = security_schemes

    # Convert body/formData parameters to requestBody in paths
    for path_key, path_item in converted.get("paths", {}).items():
        if not isinstance(path_item, dict):
            continue
        for method in ("get", "post", "put", "patch", "delete", "options", "head"):
            op = path_item.get(method)
            if not op or not isinstance(op, dict):
                continue
            params = op.get("parameters", [])
            new_params = []
            body_schema = None
            for p in params:
                if p.get("in") == "body":
                    body_schema = p.get("schema", {})
                elif p.get("in") != "formData":
                    new_params.append(p)
            if body_schema:
                op["requestBody"] = {
                    "content": {"application/json": {"schema": body_schema}}
                }
            op["parameters"] = new_params

            # Convert produces to response content types
            produces = op.get("produces", spec.get("produces", ["application/json"]))
            content_type = produces[0] if produces else "application/json"
            responses = op.get("responses", {})
            for code, resp in responses.items():
                if isinstance(resp, dict) and "schema" in resp:
                    resp["content"] = {content_type: {"schema": resp.pop("schema")}}

    return converted


def parse_auth(spec):
    """Extract authentication schemes from the spec."""
    auth_list = []
    schemes = {}
    if "components" in spec and "securitySchemes" in spec["components"]:
        schemes = spec["components"]["securitySchemes"]
    elif "components" in spec and "securityDefinitions" in spec["components"]:
        schemes = spec["components"]["securityDefinitions"]

    for name, scheme in schemes.items():
        auth_entry = {"name": name, "type": scheme.get("type", ""), "in": "", "scheme": ""}
        if scheme.get("type") == "apiKey":
            auth_entry["in"] = scheme.get("in", "header")
            auth_entry["name"] = scheme.get("name", name)
        elif scheme.get("type") == "http":
            auth_entry["scheme"] = scheme.get("scheme", "bearer")
        elif scheme.get("type") == "oauth2":
            auth_entry["scheme"] = "oauth2"
        auth_list.append(auth_entry)
    return auth_list


def parse_endpoints(spec):
    """Extract all endpoints from the spec paths."""
    endpoints = []
    paths = spec.get("paths", {})
    for path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        for method in ("get", "post", "put", "patch", "delete", "options", "head"):
            op = path_item.get(method)
            if not op or not isinstance(op, dict):
                continue

            op_id = op.get("operationId", "")
            if not op_id:
                safe_path = path.strip("/").replace("/", "_").replace("{", "").replace("}", "")
                op_id = f"{method}_{safe_path}" if safe_path else method

            tags = op.get("tags", ["default"])
            tag = tags[0] if tags else "default"

            # Parameters
            params = []
            for p in op.get("parameters", []):
                if not isinstance(p, dict):
                    continue
                p_schema = p.get("schema", {"type": "string"})
                params.append({
                    "name": p.get("name", ""),
                    "in": p.get("in", "query"),
                    "required": p.get("required", False),
                    "schema": p_schema,
                    "example": p.get("example", generate_example(p_schema)),
                })

            # Request body
            request_body = None
            rb = op.get("requestBody", {})
            if rb and isinstance(rb, dict):
                content = rb.get("content", {})
                for ct, ct_val in content.items():
                    schema = ct_val.get("schema", {})
                    _, example = extract_schema_with_example(schema)
                    request_body = {
                        "contentType": ct,
                        "schema": schema,
                        "example": ct_val.get("example", example),
                    }
                    break

            # Responses
            responses = {}
            for code, resp in op.get("responses", {}).items():
                if not isinstance(resp, dict):
                    continue
                resp_entry = {"description": resp.get("description", "")}
                content = resp.get("content", {})
                for ct, ct_val in content.items():
                    schema = ct_val.get("schema", {})
                    _, example = extract_schema_with_example(schema)
                    resp_entry["contentType"] = ct
                    resp_entry["schema"] = schema
                    resp_entry["example"] = ct_val.get("example", example)
                    break
                responses[str(code)] = resp_entry

            # Security
            op_security = op.get("security", spec.get("security", []))
            auth_refs = []
            for sec in op_security:
                if isinstance(sec, dict):
                    auth_refs.extend(sec.keys())

            endpoints.append({
                "operationId": op_id,
                "method": method.upper(),
                "path": path,
                "tag": tag,
                "summary": op.get("summary", ""),
                "description": op.get("description", ""),
                "parameters": params,
                "requestBody": request_body,
                "responses": responses,
                "auth": auth_refs,
            })
    return endpoints


def extract_schemas(spec):
    """Extract component schemas."""
    schemas = {}
    components = spec.get("components", {})
    for name, schema in components.get("schemas", {}).items():
        schemas[name] = schema
    return schemas


def main():
    parser = argparse.ArgumentParser(description="Parse OpenAPI/Swagger spec to IR JSON")
    parser.add_argument("spec", help="Path to spec file (YAML or JSON)")
    parser.add_argument("--output", "-o", help="Output file (default: stdout)")
    args = parser.parse_args()

    if not os.path.isfile(args.spec):
        print(f"Error: Spec file not found: {args.spec}", file=sys.stderr)
        sys.exit(1)

    spec = load_spec(args.spec)

    # Detect version
    if spec.get("swagger") == "2.0":
        spec = convert_swagger2(spec)
    elif not str(spec.get("openapi", "")).startswith("3."):
        print("Error: Unsupported spec version. Expected OpenAPI 3.x or Swagger 2.0", file=sys.stderr)
        sys.exit(1)

    # Resolve $ref
    spec = resolve_refs(spec)

    # Build IR
    info = spec.get("info", {})
    servers = spec.get("servers", [{"url": "https://api.example.com"}])
    tags = spec.get("tags", [])

    ir = {
        "info": {
            "title": info.get("title", "API Documentation"),
            "version": info.get("version", "1.0.0"),
            "description": info.get("description", ""),
        },
        "servers": [{"url": s.get("url", ""), "description": s.get("description", "")} for s in servers],
        "auth": parse_auth(spec),
        "tags": [{"name": t.get("name", ""), "description": t.get("description", "")} for t in tags],
        "endpoints": parse_endpoints(spec),
        "schemas": extract_schemas(spec),
    }

    output = json.dumps(ir, indent=2)
    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w") as f:
            f.write(output)
    else:
        print(output)


if __name__ == "__main__":
    main()
