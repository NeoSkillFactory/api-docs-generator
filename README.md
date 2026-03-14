# api-docs-generator

![Audit](https://img.shields.io/badge/audit%3A%20PASS-brightgreen) ![License](https://img.shields.io/badge/license-MIT-blue) ![OpenClaw](https://img.shields.io/badge/OpenClaw-skill-orange)

> Automatically generates comprehensive, interactive API documentation from OpenAPI specs by creating live demo endpoints and example code snippets f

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

## Installation

### OpenClaw (recommended)

Copy the skill into your OpenClaw skills directory:

```bash
git clone https://github.com/NeoSkillFactory/api-docs-generator.git
cp -r api-docs-generator ~/.openclaw/skills/api-docs-generator
```

### Standalone

```bash
git clone https://github.com/NeoSkillFactory/api-docs-generator.git
cd api-docs-generator
npm install
```

## License

MIT © NeoSkillFactory
