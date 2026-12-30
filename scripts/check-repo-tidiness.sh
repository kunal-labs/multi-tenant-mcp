#!/usr/bin/env bash
set -euo pipefail

FAIL=0

check_fail() {
  echo "TIDY FAIL: $1" >&2
  FAIL=1
}

# 1. Verify Makefile recipes are single-line @./scripts/<target>.sh with no inline logic.
current_target=""
recipe_count=0
while IFS= read -r line || [[ -n "$line" ]]; do
  if [[ "$line" =~ ^([a-zA-Z0-9_-]+): ]]; then
    current_target="${BASH_REMATCH[1]}"
    recipe_count=0
    continue
  fi
  if [[ "$line" == $'\t'* ]]; then
    recipe_count=$((recipe_count + 1))
    recipe="${line#$'\t'}"
    if [[ "$recipe_count" -gt 1 ]]; then
      check_fail "Makefile target '$current_target' has more than one recipe line"
    fi
    if [[ ! "$recipe" =~ ^@\./scripts/[a-zA-Z0-9_-]+\.sh$ ]]; then
      check_fail "Makefile target '$current_target' recipe must be '@./scripts/<target>.sh', got: $recipe"
    fi
    if [[ "$recipe" =~ (if |for |&&|;|\|) ]]; then
      check_fail "Makefile target '$current_target' contains inline shell logic: $recipe"
    fi
  fi
done < Makefile

# 2. Verify all scripts/*.sh exist, are executable, and start with strict bash header.
for script in scripts/*.sh; do
  if [[ ! -x "$script" ]]; then
    check_fail "$script is not executable"
  fi
  line1="$(sed -n '1p' "$script")"
  line2="$(sed -n '2p' "$script")"
  if [[ "$line1" != "#!/usr/bin/env bash" ]]; then
    check_fail "$script must start with '#!/usr/bin/env bash'"
  fi
  if [[ "$line2" != "set -euo pipefail" ]]; then
    check_fail "$script must have 'set -euo pipefail' on line 2"
  fi
done

# 3. Verify README.md documents all make targets.
for target in build test run clean help; do
  if ! grep -q "make ${target}" README.md; then
    check_fail "README.md does not document 'make ${target}'"
  fi
done

if [[ "$FAIL" -ne 0 ]]; then
  exit 1
fi
echo "Repository tidiness check passed."
