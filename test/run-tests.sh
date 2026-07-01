#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(dirname "$SCRIPT_DIR")"
FIXTURE="$SCRIPT_DIR/fixtures/petstore.yaml"
PASS=0
FAIL=0
TOTAL=0

pass() { PASS=$((PASS+1)); TOTAL=$((TOTAL+1)); echo "  PASS: $1"; }
fail() { FAIL=$((FAIL+1)); TOTAL=$((TOTAL+1)); echo "  FAIL: $1"; }

echo "=== api-docs-generator test suite ==="
echo ""

# --- Test 1: parse-spec.py produces valid IR ---
echo "[1] parse-spec.py standalone"
IR_OUT=$(mktemp)
trap 'rm -f "$IR_OUT"' EXIT
if python3 "$SKILL_DIR/scripts/parse-spec.py" "$FIXTURE" --output "$IR_OUT" 2>&1; then
    # Validate IR structure
    EP_COUNT=$(python3 -c "import json; ir=json.load(open('$IR_OUT')); print(len(ir['endpoints']))")
    if [[ "$EP_COUNT" -eq 6 ]]; then
        pass "parsed 6 endpoints from petstore"
    else
        fail "expected 6 endpoints, got $EP_COUNT"
    fi
    # Check required IR fields
    if python3 -c "import json; ir=json.load(open('$IR_OUT')); assert 'info' in ir; assert 'servers' in ir; assert 'auth' in ir; assert 'schemas' in ir" 2>&1; then
        pass "IR has required top-level fields (info, servers, auth, schemas)"
    else
        fail "IR missing required fields"
    fi
    # Check auth extraction
    AUTH_COUNT=$(python3 -c "import json; ir=json.load(open('$IR_OUT')); print(len(ir['auth']))")
    if [[ "$AUTH_COUNT" -eq 2 ]]; then
        pass "extracted 2 auth schemes (bearer + apiKey)"
    else
        fail "expected 2 auth schemes, got $AUTH_COUNT"
    fi
    # Check schema extraction
    SCHEMA_COUNT=$(python3 -c "import json; ir=json.load(open('$IR_OUT')); print(len(ir['schemas']))")
    if [[ "$SCHEMA_COUNT" -eq 2 ]]; then
        pass "extracted 2 schemas (Pet, Error)"
    else
        fail "expected 2 schemas, got $SCHEMA_COUNT"
    fi
else
    fail "parse-spec.py exited with error"
fi

# Parse a compact real-world OpenAPI 3.1 fixture with API key auth.
XQUIK_IR=$(mktemp)
if python3 "$SKILL_DIR/scripts/parse-spec.py" "$SCRIPT_DIR/fixtures/xquik.yaml" --output "$XQUIK_IR" 2>&1; then
    if python3 -c "import json; ir=json.load(open('$XQUIK_IR')); assert ir['info']['title'] == 'Xquik API'; assert ir['endpoints'][0]['operationId'] == 'searchTweets'; assert ir['endpoints'][0]['auth'] == ['apiKey']; assert ir['auth'][0]['name'] == 'x-api-key'" 2>&1; then
        pass "parsed Xquik OpenAPI 3.1 search fixture with api key auth"
    else
        fail "Xquik fixture IR did not match expected endpoint and auth"
    fi
else
    fail "parse-spec.py failed on Xquik fixture"
fi
rm -f "$XQUIK_IR"

# --- Test 2: generate-snippets.py ---
echo ""
echo "[2] generate-snippets.py"
SNIPPETS_OUT=$(mktemp)
trap 'rm -f "$IR_OUT" "$SNIPPETS_OUT"' EXIT
if python3 "$SKILL_DIR/scripts/generate-snippets.py" "$IR_OUT" --output "$SNIPPETS_OUT" 2>&1; then
    SNIPPET_OPS=$(python3 -c "import json; s=json.load(open('$SNIPPETS_OUT')); print(len(s))")
    if [[ "$SNIPPET_OPS" -eq 6 ]]; then
        pass "generated snippets for 6 operations"
    else
        fail "expected snippets for 6 ops, got $SNIPPET_OPS"
    fi
    # Check all 6 languages present
    LANG_COUNT=$(python3 -c "import json; s=json.load(open('$SNIPPETS_OUT')); print(len(list(s.values())[0]))")
    if [[ "$LANG_COUNT" -eq 6 ]]; then
        pass "6 languages per endpoint (curl, python, javascript, go, ruby, java)"
    else
        fail "expected 6 languages, got $LANG_COUNT"
    fi
    # Check snippets contain the base URL
    if python3 -c "import json; s=json.load(open('$SNIPPETS_OUT')); assert 'petstore.example.com' in s['listPets']['curl']" 2>&1; then
        pass "curl snippet contains correct base URL"
    else
        fail "curl snippet missing base URL"
    fi
else
    fail "generate-snippets.py exited with error"
fi

# --- Test 3: Full pipeline (multi-file output) ---
echo ""
echo "[3] Full pipeline - multi-file output"
MULTI_OUT=$(mktemp -d)
trap 'rm -f "$IR_OUT" "$SNIPPETS_OUT"; rm -rf "$MULTI_OUT"' EXIT
if bash "$SKILL_DIR/scripts/generate.sh" "$FIXTURE" --output "$MULTI_OUT" 2>&1; then
    if [[ -f "$MULTI_OUT/index.html" ]]; then
        pass "index.html created"
    else
        fail "index.html not found"
    fi
    if [[ -f "$MULTI_OUT/styles.css" ]]; then
        pass "styles.css created"
    else
        fail "styles.css not found"
    fi
    if [[ -f "$MULTI_OUT/interactive.js" ]]; then
        pass "interactive.js created"
    else
        fail "interactive.js not found"
    fi
    # Check HTML contains endpoint data
    if grep -q "listPets" "$MULTI_OUT/index.html"; then
        pass "HTML contains listPets endpoint"
    else
        fail "HTML missing listPets endpoint"
    fi
    if grep -q "Petstore API" "$MULTI_OUT/index.html"; then
        pass "HTML contains API title"
    else
        fail "HTML missing API title"
    fi
else
    fail "generate.sh multi-file failed"
fi

# --- Test 4: Full pipeline (single-file output) ---
echo ""
echo "[4] Full pipeline - single-file output"
SINGLE_OUT=$(mktemp -d)
trap 'rm -f "$IR_OUT" "$SNIPPETS_OUT"; rm -rf "$MULTI_OUT" "$SINGLE_OUT"' EXIT
if bash "$SKILL_DIR/scripts/generate.sh" "$FIXTURE" --output "$SINGLE_OUT" --single-file 2>&1; then
    if [[ -f "$SINGLE_OUT/index.html" ]]; then
        pass "single-file index.html created"
    else
        fail "single-file index.html not found"
    fi
    # Should NOT have separate CSS/JS files
    if [[ ! -f "$SINGLE_OUT/styles.css" ]] && [[ ! -f "$SINGLE_OUT/interactive.js" ]]; then
        pass "no separate CSS/JS files in single-file mode"
    else
        fail "unexpected separate files in single-file mode"
    fi
    # CSS should be inlined
    if grep -q "<style>" "$SINGLE_OUT/index.html"; then
        pass "CSS is inlined in HTML"
    else
        fail "CSS not inlined"
    fi
    # File should be substantial
    SIZE=$(wc -c < "$SINGLE_OUT/index.html")
    if [[ "$SIZE" -gt 10000 ]]; then
        pass "single-file output is substantial ($SIZE bytes)"
    else
        fail "single-file output too small ($SIZE bytes)"
    fi
else
    fail "generate.sh single-file failed"
fi

# --- Test 5: Error handling ---
echo ""
echo "[5] Error handling"
if bash "$SKILL_DIR/scripts/generate.sh" nonexistent_file.yaml 2>/dev/null; then
    fail "should fail on missing file"
else
    pass "exits with error on missing spec file"
fi

if python3 "$SKILL_DIR/scripts/parse-spec.py" nonexistent_file.yaml 2>/dev/null; then
    fail "parse-spec.py should fail on missing file"
else
    pass "parse-spec.py exits with error on missing file"
fi

# --- Test 6: Malformed spec handling ---
echo ""
echo "[6] Edge cases"
MALFORMED=$(mktemp "${TMPDIR:-/tmp}/api-docs-malformed.XXXXXX.yaml")
echo "not_valid: true" > "$MALFORMED"
trap 'rm -f "$IR_OUT" "$SNIPPETS_OUT" "$MALFORMED"; rm -rf "$MULTI_OUT" "$SINGLE_OUT"' EXIT
if python3 "$SKILL_DIR/scripts/parse-spec.py" "$MALFORMED" 2>/dev/null; then
    fail "should reject spec without openapi/swagger version"
else
    pass "rejects spec without openapi/swagger version"
fi

# Test with --title override
TITLE_OUT=$(mktemp -d)
trap 'rm -f "$IR_OUT" "$SNIPPETS_OUT" "$MALFORMED"; rm -rf "$MULTI_OUT" "$SINGLE_OUT" "$TITLE_OUT"' EXIT
if bash "$SKILL_DIR/scripts/generate.sh" "$FIXTURE" --output "$TITLE_OUT" --title "Custom Title" --single-file 2>&1; then
    if grep -q "Custom Title" "$TITLE_OUT/index.html"; then
        pass "title override works"
    else
        fail "title override not applied"
    fi
else
    fail "generate.sh with --title failed"
fi

# --- Test 7: $ref resolution ---
echo ""
echo "[7] \$ref resolution"
if python3 -c "
import json
ir = json.load(open('$IR_OUT'))
# The Pet schema should be resolved (not a \$ref)
create_pet = [e for e in ir['endpoints'] if e['operationId'] == 'createPet'][0]
rb = create_pet.get('requestBody', {})
schema = rb.get('schema', {})
assert 'properties' in schema or 'type' in schema, f'Schema not resolved: {schema}'
print('resolved')
" 2>&1; then
    pass "\$ref schemas are resolved in endpoints"
else
    fail "\$ref schemas not resolved"
fi

# --- Summary ---
echo ""
echo "=== Results: $PASS passed, $FAIL failed, $TOTAL total ==="
if [[ "$FAIL" -gt 0 ]]; then
    exit 1
fi
