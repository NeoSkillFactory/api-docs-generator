#!/usr/bin/env python3
"""Generate multi-language code snippets from the intermediate representation."""

import argparse
import json
import os
import sys

try:
    import chevron
except ImportError:
    print("Error: chevron is required. Install with: pip install chevron", file=sys.stderr)
    sys.exit(1)

DEFAULT_TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "references", "snippet-templates")
DEFAULT_LANGUAGES = "curl,python,javascript,go,ruby,java"


def build_template_context(endpoint, server_url):
    """Build a Mustache template context for an endpoint."""
    path = endpoint["path"]
    method = endpoint["method"]
    method_lower = method.lower()

    # Build full URL with path param placeholders
    url = server_url.rstrip("/") + path

    # Collect headers
    headers = []
    query_params = []
    has_body = False
    body_json = ""

    # Content-type header for request body
    if endpoint.get("requestBody"):
        rb = endpoint["requestBody"]
        ct = rb.get("contentType", "application/json")
        headers.append({"name": "Content-Type", "value": ct})
        if rb.get("example") is not None:
            body_json = json.dumps(rb["example"], indent=2)
            has_body = True

    # Parameters
    for param in endpoint.get("parameters", []):
        loc = param.get("in", "query")
        example_val = param.get("example", "value")
        if example_val is None:
            example_val = "value"
        if loc == "header":
            headers.append({"name": param["name"], "value": str(example_val)})
        elif loc == "query":
            query_params.append({"name": param["name"], "value": str(example_val)})
        elif loc == "path":
            url = url.replace("{" + param["name"] + "}", str(example_val))

    # Build query string
    query_string = ""
    if query_params:
        qs_parts = [f"{qp['name']}={qp['value']}" for qp in query_params]
        query_string = "?" + "&".join(qs_parts)

    full_url = url + query_string

    # Auth header
    auth_header = ""
    if endpoint.get("auth"):
        auth_header = "Bearer <token>"
        headers.append({"name": "Authorization", "value": auth_header})

    # Headers formatting
    has_headers = len(headers) > 0
    headers_json = json.dumps({h["name"]: h["value"] for h in headers}, indent=4) if headers else "{}"

    return {
        "url": full_url,
        "url_no_query": url,
        "method": method,
        "method_lower": method_lower,
        "method_capitalized": method.capitalize(),
        "has_headers": has_headers,
        "headers": headers,
        "headers_json": headers_json,
        "query_params": query_params,
        "has_query_params": len(query_params) > 0,
        "has_body": has_body,
        "body": body_json,
        "body_oneline": body_json.replace("\n", "").replace("  ", "") if body_json else "",
        "auth_header": auth_header,
        "has_auth": bool(auth_header),
    }


def main():
    parser = argparse.ArgumentParser(description="Generate code snippets from IR")
    parser.add_argument("ir", help="Path to intermediate representation JSON")
    parser.add_argument("--languages", default=DEFAULT_LANGUAGES, help="Comma-separated list of languages")
    parser.add_argument("--templates-dir", default=DEFAULT_TEMPLATES_DIR, help="Path to snippet templates")
    parser.add_argument("--output", "-o", help="Output file (default: stdout)")
    args = parser.parse_args()

    with open(args.ir, "r") as f:
        ir = json.load(f)

    languages = [lang.strip() for lang in args.languages.split(",")]
    server_url = ir["servers"][0]["url"] if ir.get("servers") else "https://api.example.com"

    # Load templates
    templates = {}
    for lang in languages:
        tmpl_path = os.path.join(args.templates_dir, f"{lang}.mustache")
        if os.path.isfile(tmpl_path):
            with open(tmpl_path, "r") as f:
                templates[lang] = f.read()
        else:
            print(f"Warning: No template found for '{lang}' at {tmpl_path}", file=sys.stderr)

    # Generate snippets
    snippets = {}
    for endpoint in ir.get("endpoints", []):
        op_id = endpoint["operationId"]
        ctx = build_template_context(endpoint, server_url)
        snippets[op_id] = {}
        for lang, tmpl in templates.items():
            try:
                rendered = chevron.render(tmpl, ctx)
                snippets[op_id][lang] = rendered.strip()
            except Exception as e:
                snippets[op_id][lang] = f"# Error generating snippet: {e}"

    output = json.dumps(snippets, indent=2)
    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w") as f:
            f.write(output)
    else:
        print(output)


if __name__ == "__main__":
    main()
