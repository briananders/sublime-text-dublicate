#!/bin/bash
# Publish the stamped checkout only after its repository checks succeed.
set -euo pipefail
: "${RELEASE_VERSION:?Run through scripts/release.py}"
: "${RELEASE_SHA:?Missing source commit}"
: "${RELEASE_TAG:?Missing destination tag}"
npm ci
npm audit --audit-level=moderate
xvfb-run -a bash scripts/check.sh
npm run package
# The source SHA is recorded by the release tag; never bump inside vsce.
npx --no-install vsce publish --skip-duplicate
ARTIFACTS=(./*.vsix)

# A destination-specific release tag is the successful-publication checkpoint.
gh release create "$RELEASE_TAG" "${ARTIFACTS[@]}" --target "$RELEASE_SHA" --title "$RELEASE_TAG" --notes "Automated release of $RELEASE_SHA. Version $RELEASE_VERSION."
