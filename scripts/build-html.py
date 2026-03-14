#!/usr/bin/env python3
"""Build interactive HTML documentation from IR and snippets."""

import argparse
import html
import json
import os
import sys


METHOD_COLORS = {
    "GET": "#61affe",
    "POST": "#49cc90",
    "PUT": "#fca130",
    "PATCH": "#50e3c2",
    "DELETE": "#f93e3e",
    "OPTIONS": "#0d5aa7",
    "HEAD": "#9012fe",
}


def render_schema_table(schema, depth=0):
    """Render a schema as an HTML table with nested properties."""
    if not schema or not isinstance(schema, dict):
        return ""

    schema_type = schema.get("type", "object")
    if schema_type == "array":
        items = schema.get("items", {})
        rows = f'<tr><td style="padding-left:{depth*20}px"><em>items[]</em></td><td>{items.get("type", "any")}</td><td></td><td>{html.escape(items.get("description", ""))}</td></tr>'
        rows += render_schema_rows(items, depth + 1)
        return rows

    return render_schema_rows(schema, depth)


def render_schema_rows(schema, depth=0):
    """Render schema properties as table rows."""
    if not isinstance(schema, dict):
        return ""
    props = schema.get("properties", {})
    required = schema.get("required", [])
    rows = ""
    for name, prop in props.items():
        prop_type = prop.get("type", "any")
        if "enum" in prop:
            prop_type = f'enum: {", ".join(str(e) for e in prop["enum"])}'
        req_marker = '<span class="required">*</span>' if name in required else ""
        desc = html.escape(prop.get("description", ""))
        rows += f'<tr><td style="padding-left:{depth*20}px"><code>{html.escape(name)}</code>{req_marker}</td>'
        rows += f'<td>{html.escape(str(prop_type))}</td><td>{req_marker and "Yes" or "No"}</td><td>{desc}</td></tr>'
        if prop.get("type") == "object" and prop.get("properties"):
            rows += render_schema_rows(prop, depth + 1)
        if prop.get("type") == "array" and prop.get("items", {}).get("properties"):
            rows += render_schema_rows(prop["items"], depth + 1)
    # Handle composition
    for key in ("oneOf", "anyOf", "allOf"):
        if key in schema:
            for i, variant in enumerate(schema[key]):
                rows += f'<tr><td style="padding-left:{depth*20}px" colspan="4"><em>{key}[{i}]</em></td></tr>'
                rows += render_schema_rows(variant, depth + 1)
    return rows


def build_endpoint_html(endpoint, snippets_for_op):
    """Build the HTML block for a single endpoint."""
    method = endpoint["method"]
    path = html.escape(endpoint["path"])
    color = METHOD_COLORS.get(method, "#333")
    op_id = endpoint["operationId"]
    safe_id = html.escape(op_id)

    parts = []
    parts.append(f'<div class="endpoint" id="endpoint-{safe_id}" data-method="{method}" data-path="{path}" data-tag="{html.escape(endpoint.get("tag", ""))}">')
    parts.append(f'<div class="endpoint-header" onclick="toggleEndpoint(\'{safe_id}\')">')
    parts.append(f'<span class="method-badge" style="background:{color}">{method}</span>')
    parts.append(f'<span class="endpoint-path">{path}</span>')
    if endpoint.get("summary"):
        parts.append(f'<span class="endpoint-summary">{html.escape(endpoint["summary"])}</span>')
    parts.append("</div>")
    parts.append(f'<div class="endpoint-body" id="body-{safe_id}" style="display:none">')

    if endpoint.get("description"):
        parts.append(f'<p class="description">{html.escape(endpoint["description"])}</p>')

    # Parameters table
    if endpoint.get("parameters"):
        parts.append('<h4>Parameters</h4>')
        parts.append('<table class="params-table"><thead><tr><th>Name</th><th>Location</th><th>Type</th><th>Required</th><th>Description</th></tr></thead><tbody>')
        for p in endpoint["parameters"]:
            p_type = p.get("schema", {}).get("type", "string")
            req = "Yes" if p.get("required") else "No"
            parts.append(f'<tr><td><code>{html.escape(p["name"])}</code></td><td>{html.escape(p.get("in", ""))}</td>'
                         f'<td>{html.escape(str(p_type))}</td><td>{req}</td><td>{html.escape(str(p.get("schema", {}).get("description", "")))}</td></tr>')
        parts.append("</tbody></table>")

    # Request body
    if endpoint.get("requestBody"):
        rb = endpoint["requestBody"]
        parts.append('<h4>Request Body</h4>')
        parts.append(f'<p>Content-Type: <code>{html.escape(rb.get("contentType", "application/json"))}</code></p>')
        if rb.get("schema"):
            parts.append('<table class="schema-table"><thead><tr><th>Field</th><th>Type</th><th>Required</th><th>Description</th></tr></thead><tbody>')
            parts.append(render_schema_table(rb["schema"]))
            parts.append("</tbody></table>")
        if rb.get("example") is not None:
            parts.append(f'<h5>Example</h5><pre class="example-body"><code>{html.escape(json.dumps(rb["example"], indent=2))}</code></pre>')

    # Responses
    if endpoint.get("responses"):
        parts.append('<h4>Responses</h4>')
        for code, resp in endpoint["responses"].items():
            parts.append(f'<div class="response-block"><span class="status-code">{html.escape(str(code))}</span> {html.escape(resp.get("description", ""))}</div>')
            if resp.get("schema"):
                parts.append('<table class="schema-table"><thead><tr><th>Field</th><th>Type</th><th>Required</th><th>Description</th></tr></thead><tbody>')
                parts.append(render_schema_table(resp["schema"]))
                parts.append("</tbody></table>")
            if resp.get("example") is not None:
                parts.append(f'<pre class="example-body"><code>{html.escape(json.dumps(resp["example"], indent=2))}</code></pre>')

    # Code snippets
    if snippets_for_op:
        parts.append('<h4>Code Examples</h4>')
        parts.append(f'<div class="snippet-tabs" id="tabs-{safe_id}">')
        lang_list = list(snippets_for_op.keys())
        for i, lang in enumerate(lang_list):
            active = " active" if i == 0 else ""
            parts.append(f'<button class="tab-btn{active}" onclick="switchTab(\'{safe_id}\', \'{lang}\')">{html.escape(lang)}</button>')
        parts.append("</div>")
        for i, (lang, code) in enumerate(snippets_for_op.items()):
            display = "block" if i == 0 else "none"
            parts.append(f'<pre class="snippet" id="snippet-{safe_id}-{lang}" style="display:{display}"><code>{html.escape(code)}</code></pre>')

    # Try it console
    parts.append(f'<div class="try-it">')
    parts.append(f'<h4>Try it</h4>')
    parts.append(f'<button class="try-btn" onclick="sendRequest(\'{safe_id}\')">Send Request</button>')
    parts.append(f'<pre class="try-response" id="response-{safe_id}"></pre>')
    parts.append("</div>")

    parts.append("</div></div>")
    return "\n".join(parts)


def build_search_index(endpoints):
    """Build a JSON search index for client-side search."""
    index = []
    for ep in endpoints:
        index.append({
            "operationId": ep["operationId"],
            "path": ep["path"],
            "method": ep["method"],
            "summary": ep.get("summary", ""),
            "tag": ep.get("tag", ""),
        })
    return index


def main():
    parser = argparse.ArgumentParser(description="Build HTML docs from IR and snippets")
    parser.add_argument("ir", help="Path to IR JSON")
    parser.add_argument("snippets", help="Path to snippets JSON")
    parser.add_argument("--template", required=True, help="Path to HTML template")
    parser.add_argument("--styles", required=True, help="Path to CSS file")
    parser.add_argument("--js", required=True, help="Path to JS file")
    parser.add_argument("--output", "-o", default="./api-docs", help="Output directory")
    parser.add_argument("--single-file", action="store_true", help="Inline all assets")
    parser.add_argument("--title", help="Override title")
    parser.add_argument("--base-url", help="Override base URL")
    args = parser.parse_args()

    with open(args.ir, "r") as f:
        ir = json.load(f)
    with open(args.snippets, "r") as f:
        snippets = json.load(f)
    with open(args.template, "r") as f:
        template_html = f.read()
    with open(args.styles, "r") as f:
        css = f.read()
    with open(args.js, "r") as f:
        js = f.read()

    title = args.title or ir["info"].get("title", "API Documentation")
    version = ir["info"].get("version", "")
    description = ir["info"].get("description", "")
    base_url = args.base_url or (ir["servers"][0]["url"] if ir.get("servers") else "")

    # Group endpoints by tag
    tags_map = {}
    for ep in ir.get("endpoints", []):
        tag = ep.get("tag", "default")
        tags_map.setdefault(tag, []).append(ep)

    # Build sidebar nav
    nav_html = '<nav class="sidebar-nav">\n'
    for tag, eps in tags_map.items():
        nav_html += f'<div class="nav-group"><h3 class="nav-tag">{html.escape(tag)}</h3>\n'
        for ep in eps:
            color = METHOD_COLORS.get(ep["method"], "#333")
            nav_html += f'<a href="#endpoint-{html.escape(ep["operationId"])}" class="nav-link">'
            nav_html += f'<span class="nav-method" style="color:{color}">{ep["method"]}</span> '
            nav_html += f'{html.escape(ep["path"])}</a>\n'
        nav_html += "</div>\n"
    nav_html += "</nav>"

    # Build endpoint content
    content_html = ""
    for tag, eps in tags_map.items():
        content_html += f'<section class="tag-section"><h2>{html.escape(tag)}</h2>\n'
        for ep in eps:
            snippets_for_op = snippets.get(ep["operationId"], {})
            content_html += build_endpoint_html(ep, snippets_for_op) + "\n"
        content_html += "</section>\n"

    # Auth section
    auth_html = ""
    if ir.get("auth"):
        auth_html = '<div class="auth-section"><h3>Authentication</h3>\n'
        for auth in ir["auth"]:
            auth_type = auth.get("type", "")
            if auth_type == "http" and auth.get("scheme") == "bearer":
                auth_html += '<div class="auth-input"><label>Bearer Token:</label><input type="text" id="auth-bearer" placeholder="Enter token" onchange="updateAuth()"></div>\n'
            elif auth_type == "apiKey":
                auth_html += f'<div class="auth-input"><label>API Key ({html.escape(auth.get("name", ""))}):</label><input type="text" id="auth-apikey" placeholder="Enter API key" onchange="updateAuth()"></div>\n'
        auth_html += "</div>"

    # Search index
    search_index = build_search_index(ir.get("endpoints", []))

    # Replace placeholders in template
    final_html = template_html
    final_html = final_html.replace("{{TITLE}}", html.escape(title))
    final_html = final_html.replace("{{VERSION}}", html.escape(version))
    final_html = final_html.replace("{{DESCRIPTION}}", html.escape(description))
    final_html = final_html.replace("{{BASE_URL}}", html.escape(base_url))
    final_html = final_html.replace("{{NAV}}", nav_html)
    final_html = final_html.replace("{{AUTH}}", auth_html)
    final_html = final_html.replace("{{CONTENT}}", content_html)
    final_html = final_html.replace("{{SEARCH_INDEX}}", json.dumps(search_index))

    if args.single_file:
        final_html = final_html.replace('<link rel="stylesheet" href="styles.css">', f"<style>{css}</style>")
        final_html = final_html.replace('<script src="interactive.js"></script>', f"<script>{js}</script>")
    else:
        pass  # CSS/JS linked externally

    # Write output
    os.makedirs(args.output, exist_ok=True)
    with open(os.path.join(args.output, "index.html"), "w") as f:
        f.write(final_html)

    if not args.single_file:
        with open(os.path.join(args.output, "styles.css"), "w") as f:
            f.write(css)
        with open(os.path.join(args.output, "interactive.js"), "w") as f:
            f.write(js)

    endpoint_count = len(ir.get("endpoints", []))
    print(f"Documentation generated: {args.output}/index.html ({endpoint_count} endpoints)")


if __name__ == "__main__":
    main()
