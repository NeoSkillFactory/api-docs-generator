# OpenAPI Cheatsheet — Supported Features

## Spec Versions
- **OpenAPI 3.0.x** — Full support
- **OpenAPI 3.1.x** — Full support (JSON Schema alignment)
- **Swagger 2.0** — Converted to OpenAPI 3.x internally

## Data Types
| Type | Formats |
|---|---|
| `string` | `date`, `date-time`, `email`, `uri`, `uuid`, `byte`, `binary`, `password` |
| `integer` | `int32`, `int64` |
| `number` | `float`, `double` |
| `boolean` | — |
| `array` | via `items` |
| `object` | via `properties` |

## Composition Keywords
- **`allOf`** — Merged into single schema
- **`oneOf`** — Rendered as variant tables with discriminator
- **`anyOf`** — Rendered as variant tables
- **`discriminator`** — Noted in variant display

## Parameters
- **`in: path`** — Interpolated into URL
- **`in: query`** — Appended as query string
- **`in: header`** — Added to request headers
- **`in: cookie`** — Documented but not sent in snippets

## Authentication
- **API Key** (`apiKey` in header/query)
- **HTTP Bearer** (`http` scheme `bearer`)
- **HTTP Basic** (`http` scheme `basic`)
- **OAuth2** — Documented, flows displayed

## $ref Resolution
- Internal (`#/components/schemas/Name`) — Fully resolved
- External file refs — Resolved relative to spec file location
- Circular refs — Detected and broken with max depth

## Edge Cases
- Missing `operationId` → auto-generated from `METHOD /path`
- Missing `examples` → synthetic examples from schema
- `nullable: true` → noted in schema tables
- Empty `description` → omitted from output
- Swagger 2.0 `basePath` + `host` → converted to `servers[0].url`
