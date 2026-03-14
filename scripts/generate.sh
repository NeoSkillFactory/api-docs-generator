#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(dirname "$SCRIPT_DIR")"

# Defaults
OUTPUT_DIR="./api-docs"
MOCK=false
MOCK_PORT=4010
TITLE=""
BASE_URL=""
LANGUAGES="curl,python,javascript,go,ruby,java"
SINGLE_FILE=false
SPEC=""

# Parse arguments
while [[ $# -gt 0 ]]; do
    case "$1" in
        --output) OUTPUT_DIR="$2"; shift 2 ;;
        --mock) MOCK=true; shift ;;
        --mock-port) MOCK_PORT="$2"; shift 2 ;;
        --title) TITLE="$2"; shift 2 ;;
        --base-url) BASE_URL="$2"; shift 2 ;;
        --languages) LANGUAGES="$2"; shift 2 ;;
        --single-file) SINGLE_FILE=true; shift ;;
        --help|-h)
            echo "Usage: generate.sh <spec-file-or-url> [options]"
            echo ""
            echo "Options:"
            echo "  --output <dir>       Output directory (default: ./api-docs)"
            echo "  --mock               Start mock server after generation"
            echo "  --mock-port <port>   Mock server port (default: 4010)"
            echo "  --title <string>     Override doc title"
            echo "  --base-url <url>     Override base URL in snippets"
            echo "  --languages <list>   Comma-separated languages (default: curl,python,javascript,go,ruby,java)"
            echo "  --single-file        Inline CSS/JS into a single HTML file"
            exit 0
            ;;
        -*) echo "Error: Unknown option: $1" >&2; exit 1 ;;
        *) SPEC="$1"; shift ;;
    esac
done

if [[ -z "$SPEC" ]]; then
    # Try to find spec in current directory
    for candidate in openapi.yaml openapi.yml openapi.json swagger.yaml swagger.yml swagger.json; do
        if [[ -f "$candidate" ]]; then
            SPEC="$candidate"
            break
        fi
    done
    if [[ -z "$SPEC" ]]; then
        echo "Error: No spec file provided and none found in current directory." >&2
        echo "Usage: generate.sh <spec-file-or-url> [options]" >&2
        exit 1
    fi
fi

# Check dependencies
echo "Checking dependencies..."

if ! command -v python3 &>/dev/null; then
    echo "Error: python3 is required but not found." >&2
    exit 1
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
PYTHON_MAJOR=$(echo "$PYTHON_VERSION" | cut -d. -f1)
PYTHON_MINOR=$(echo "$PYTHON_VERSION" | cut -d. -f2)
if [[ "$PYTHON_MAJOR" -lt 3 ]] || [[ "$PYTHON_MAJOR" -eq 3 && "$PYTHON_MINOR" -lt 9 ]]; then
    echo "Error: Python 3.9+ required, found $PYTHON_VERSION" >&2
    exit 1
fi

for pkg in yaml jsonschema chevron; do
    if ! python3 -c "import $pkg" 2>/dev/null; then
        echo "Error: Missing Python package '$pkg'. Install with: pip install $pkg" >&2
        exit 1
    fi
done

# Handle URL specs
SPEC_FILE="$SPEC"
TEMP_DIR=$(mktemp -d)
trap 'rm -rf "$TEMP_DIR"' EXIT

if [[ "$SPEC" == http://* ]] || [[ "$SPEC" == https://* ]]; then
    echo "Downloading spec from URL..."
    SPEC_FILE="$TEMP_DIR/downloaded_spec"
    if command -v curl &>/dev/null; then
        curl -sSfL "$SPEC" -o "$SPEC_FILE" || { echo "Error: Failed to download spec from $SPEC" >&2; exit 1; }
    elif command -v wget &>/dev/null; then
        wget -q "$SPEC" -O "$SPEC_FILE" || { echo "Error: Failed to download spec from $SPEC" >&2; exit 1; }
    else
        echo "Error: curl or wget required to download spec from URL" >&2
        exit 1
    fi
    # Detect format for proper extension
    if head -c1 "$SPEC_FILE" | grep -q '{'; then
        mv "$SPEC_FILE" "$SPEC_FILE.json"
        SPEC_FILE="$SPEC_FILE.json"
    else
        mv "$SPEC_FILE" "$SPEC_FILE.yaml"
        SPEC_FILE="$SPEC_FILE.yaml"
    fi
fi

if [[ ! -f "$SPEC_FILE" ]]; then
    echo "Error: Spec file not found: $SPEC_FILE" >&2
    exit 1
fi

# Stage 1: Parse spec
echo "Parsing spec..."
IR_FILE="$TEMP_DIR/ir.json"
python3 "$SCRIPT_DIR/parse-spec.py" "$SPEC_FILE" --output "$IR_FILE" || {
    echo "Error: Failed to parse spec." >&2
    exit 1
}

# Stage 2: Generate snippets
echo "Generating code snippets..."
SNIPPETS_FILE="$TEMP_DIR/snippets.json"
python3 "$SCRIPT_DIR/generate-snippets.py" "$IR_FILE" \
    --languages "$LANGUAGES" \
    --templates-dir "$SKILL_DIR/references/snippet-templates" \
    --output "$SNIPPETS_FILE" || {
    echo "Error: Failed to generate snippets." >&2
    exit 1
}

# Stage 3: Build HTML
echo "Building documentation..."
BUILD_ARGS=(
    "$IR_FILE" "$SNIPPETS_FILE"
    --template "$SKILL_DIR/assets/template.html"
    --styles "$SKILL_DIR/assets/styles.css"
    --js "$SKILL_DIR/assets/interactive.js"
    --output "$OUTPUT_DIR"
)
[[ "$SINGLE_FILE" == true ]] && BUILD_ARGS+=(--single-file)
[[ -n "$TITLE" ]] && BUILD_ARGS+=(--title "$TITLE")
[[ -n "$BASE_URL" ]] && BUILD_ARGS+=(--base-url "$BASE_URL")

python3 "$SCRIPT_DIR/build-html.py" "${BUILD_ARGS[@]}" || {
    echo "Error: Failed to build HTML documentation." >&2
    exit 1
}

# Count endpoints
ENDPOINT_COUNT=$(python3 -c "import json; print(len(json.load(open('$IR_FILE'))['endpoints']))")
echo ""
echo "=== Generation Complete ==="
echo "Output:    $OUTPUT_DIR/index.html"
echo "Endpoints: $ENDPOINT_COUNT"
echo "Languages: $LANGUAGES"

# Stage 4: Optional mock server
if [[ "$MOCK" == true ]]; then
    echo "Starting mock server on port $MOCK_PORT..."
    bash "$SCRIPT_DIR/mock-server.sh" "$SPEC_FILE" --port "$MOCK_PORT"
fi
