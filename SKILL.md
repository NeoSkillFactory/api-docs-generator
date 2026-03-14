---
name: api-docs-generator
description: "Generates interactive API documentation with multi-language code snippets and live mock endpoints from OpenAPI specs. Use when: generate api docs, openapi documentation, swagger to docs, api reference from spec, mock api endpoints."
version: 1.0.0
metadata: {"openclaw": {"emoji": "📘", "requires": {"bins": ["python3", "node", "npx", "bash"]}}}
---

# api-docs-generator

Generates interactive API documentation with multi-language code snippets and live mock endpoints from OpenAPI 3.x and Swagger 2.0 specs. Outputs a self-contained dark-themed static site with a "Try it" console, search, and authentication support.

## Usage

```bash
# From a local file
bash scripts/generate.sh ./openapi.yaml --output ./docs

# From a URL
bash scripts/generate.sh https://petstore3.swagger.io/api/v3/openapi.json --output ./docs

# With mock server
bash scripts/generate.sh ./openapi.yaml --output ./docs --mock --mock-port 4010

# Single-file output (all CSS/JS inlined)
bash scripts/generate.sh ./openapi.yaml --output ./docs --single-file

# Mock server standalone
bash scripts/mock-server.sh ./openapi.yaml --port 4010
```

## Examples

### Petstore Quickstart

```bash
bash scripts/generate.sh test/fixtures/petstore.yaml --output ./docs
# Open docs/index.html in your browser
```

### CI Integration

```yaml
# GitHub Actions
- name: Generate API docs
  run: |
    bash scripts/generate.sh ./openapi.yaml --output ./docs --single-file
```

## When to Use / When NOT to Use

| Use when | Do NOT use when |
|---|---|
| You have an OpenAPI 3.x or Swagger 2.0 spec | Your API has no spec file |
| You need interactive docs with "Try it" | You only need a static reference page |
| You want multi-language code snippets | You need only one language's SDK docs |
| You want a mock server for frontend dev | You need a full-featured API gateway |
| You need self-contained single-file HTML | You need a hosted documentation platform |

## CLI Flags

| Flag | Default | Description |
|---|---|---|
| `<spec>` | *(required)* | Path or URL to OpenAPI 3.x / Swagger 2.0 spec |
| `--output <dir>` | `./api-docs` | Output directory for generated site |
| `--mock` | `false` | Start mock server after generation |
| `--mock-port <port>` | `4010` | Port for mock server |
| `--title <string>` | From spec `info.title` | Override doc site title |
| `--base-url <url>` | From spec `servers[0].url` | Override base URL in snippets |
| `--languages <list>` | `curl,python,javascript,go,ruby,java` | Comma-separated snippet languages |
| `--single-file` | `false` | Inline all CSS/JS into one HTML file |

## Edge Cases and Limitations

- Specs with `$ref` pointing to internal paths are resolved recursively. External file `$ref`s are not yet supported.
- `oneOf`/`anyOf`/`allOf` schemas are expanded into variant tables.
- Endpoints without `operationId` get one auto-generated from method + path.
- Missing `examples` fall back to schema-based synthetic example generation.
- Swagger 2.0 `basePath` + `host` are normalized to OpenAPI 3.x `servers[]`.
- Circular `$ref` chains are handled via deep-copy resolution with implicit depth limit.
- The "Try it" console sends real HTTP requests — it requires a running server or mock server.
