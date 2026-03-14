#!/usr/bin/env bash
set -euo pipefail

PORT=4010
SPEC=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --port) PORT="$2"; shift 2 ;;
        --help|-h)
            echo "Usage: mock-server.sh <spec-file> [--port <port>]"
            echo "  Starts a mock API server from an OpenAPI/Swagger spec."
            echo "  Default port: 4010"
            exit 0
            ;;
        -*) echo "Error: Unknown option: $1" >&2; exit 1 ;;
        *) SPEC="$1"; shift ;;
    esac
done

if [[ -z "$SPEC" ]]; then
    echo "Error: No spec file provided." >&2
    echo "Usage: mock-server.sh <spec-file> [--port <port>]" >&2
    exit 1
fi

if [[ ! -f "$SPEC" ]]; then
    echo "Error: Spec file not found: $SPEC" >&2
    exit 1
fi

# Check for Node.js
if ! command -v node &>/dev/null; then
    echo "Error: Node.js is required for the mock server." >&2
    exit 1
fi

NODE_VERSION=$(node -v | sed 's/v//' | cut -d. -f1)
if [[ "$NODE_VERSION" -lt 18 ]]; then
    echo "Error: Node 18+ required for mock server, found v$NODE_VERSION" >&2
    exit 1
fi

# Try prism first
if command -v npx &>/dev/null && npx --yes @stoplight/prism-cli --version &>/dev/null 2>&1; then
    echo "Starting Prism mock server on port $PORT..."
    trap 'kill %1 2>/dev/null; exit 0' SIGINT SIGTERM

    npx --yes @stoplight/prism-cli mock "$SPEC" --port "$PORT" --host 0.0.0.0 --cors &
    MOCK_PID=$!

    # Wait for server to be ready
    for i in $(seq 1 20); do
        if curl -sf "http://localhost:$PORT" &>/dev/null || [[ $i -eq 20 ]]; then
            break
        fi
        sleep 0.5
    done

    echo "Mock server running at http://localhost:$PORT (PID: $MOCK_PID)"
    echo "Press Ctrl+C to stop."
    wait $MOCK_PID
else
    echo "Prism not available, using built-in mock server..."

    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

    # Check for python3 and parse spec to IR
    if ! command -v python3 &>/dev/null; then
        echo "Error: python3 is required for the fallback mock server." >&2
        exit 1
    fi

    TEMP_DIR=$(mktemp -d)
    trap 'rm -rf "$TEMP_DIR"; kill %1 2>/dev/null; exit 0' SIGINT SIGTERM EXIT

    IR_FILE="$TEMP_DIR/ir.json"
    python3 "$SCRIPT_DIR/parse-spec.py" "$SPEC" --output "$IR_FILE" || {
        echo "Error: Failed to parse spec for mock server." >&2
        exit 1
    }

    # Inline Node.js mock server — pass config via env to avoid shell interpolation
    IR_FILE="$IR_FILE" MOCK_PORT="$PORT" node -e "
const http = require('http');
const fs = require('fs');
const ir = JSON.parse(fs.readFileSync(process.env.IR_FILE, 'utf8'));
const port = parseInt(process.env.MOCK_PORT, 10);

const server = http.createServer((req, res) => {
    res.setHeader('Access-Control-Allow-Origin', '*');
    res.setHeader('Access-Control-Allow-Methods', 'GET,POST,PUT,PATCH,DELETE,OPTIONS,HEAD');
    res.setHeader('Access-Control-Allow-Headers', '*');

    if (req.method === 'OPTIONS') {
        res.writeHead(204);
        res.end();
        return;
    }

    const urlPath = req.url.split('?')[0];
    const method = req.method.toUpperCase();

    // Find matching endpoint
    let matched = null;
    for (const ep of ir.endpoints) {
        const pattern = ep.path.replace(/\{[^}]+\}/g, '[^/]+');
        const regex = new RegExp('^' + pattern + '\$');
        if (regex.test(urlPath) && ep.method === method) {
            matched = ep;
            break;
        }
    }

    if (matched) {
        const firstResponse = Object.entries(matched.responses || {})[0];
        if (firstResponse) {
            const [code, respData] = firstResponse;
            res.setHeader('Content-Type', respData.contentType || 'application/json');
            res.writeHead(parseInt(code) || 200);
            res.end(JSON.stringify(respData.example || {}, null, 2));
        } else {
            res.writeHead(200);
            res.end('{}');
        }
    } else {
        res.writeHead(404);
        res.end(JSON.stringify({ error: 'Not found', path: urlPath, method }));
    }
});

server.listen(port, '0.0.0.0', () => {
    console.log('Mock server running at http://localhost:' + port + ' (PID: ' + process.pid + ')');
    console.log('Press Ctrl+C to stop.');
});
" &
    MOCK_PID=$!
    sleep 1
    wait $MOCK_PID
fi
