#!/usr/bin/env bash
# Package + install the Samsung TV app with the Tizen Studio CLI.
# Prereqs (see README): Tizen Studio with "TV Extensions", a Samsung certificate
# profile created in Certificate Manager, TV in Developer Mode and connected.
#
# Usage:  ./build-wgt.sh <certificate-profile-name> [tv-ip]
set -euo pipefail
PROFILE="${1:?certificate profile name}"
TV_IP="${2:-}"
TIZEN="${TIZEN_STUDIO:-$HOME/tizen-studio}/tools/ide/bin/tizen"
SDB="${TIZEN_STUDIO:-$HOME/tizen-studio}/tools/sdb"

HERE="$(cd "$(dirname "$0")" && pwd)"
BUILD="$HERE/build"
rm -rf "$BUILD" && mkdir -p "$BUILD"
cp "$HERE/config.xml" "$HERE/icon.png" "$HERE/../web/index.html" "$BUILD/"

"$TIZEN" package -t wgt -s "$PROFILE" -- "$BUILD"
WGT="$(ls "$BUILD"/*.wgt)"
echo "Built: $WGT"

if [ -n "$TV_IP" ]; then
  "$SDB" connect "$TV_IP"
  TARGET="$("$SDB" devices | awk 'NR>1 && $3!="" {print $3; exit}')"
  "$TIZEN" install -n "$(basename "$WGT")" -t "$TARGET" -- "$BUILD"
  echo "Installed on $TARGET — find EDI FlightBoard under Apps on the TV."
fi
