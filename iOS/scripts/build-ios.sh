#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

build_dir="$(mktemp -d)"
trap 'rm -rf -- "$build_dir"' EXIT

xcodebuild +  -project MAIDECK.xcodeproj +  -scheme MAIDECK +  -configuration Release +  -sdk iphoneos +  -destination 'generic/platform=iOS' +  -derivedDataPath "$build_dir/DerivedData" +  CODE_SIGNING_ALLOWED=NO +  CODE_SIGNING_REQUIRED=NO +  ONLY_ACTIVE_ARCH=NO +  build

app="$build_dir/DerivedData/Build/Products/Release-iphoneos/MAIDECK.app"
test -f "$app/Info.plist"
lipo -verify_arch arm64 "$app/MAIDECK"
mkdir -p "$build_dir/stage/Payload" dist
ditto "$app" "$build_dir/stage/Payload/MAIDECK.app"
ditto -c -k --keepParent "$build_dir/stage/Payload" "dist/MAI-DECK-unsigned.ipa"
unzip -tq "dist/MAI-DECK-unsigned.ipa"
