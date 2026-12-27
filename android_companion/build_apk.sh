#!/usr/bin/env bash
# Reproducible Android Companion APK builder (pure Android SDK build-tools — no heavy Gradle download needed)
# Builds and signs dist/shadow-core-ai-v3.3.0-companion.apk
# Note: generates a local signing keystore in shadow_data/android_keystore/ (gitignored, never committed!).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SRC_DIR="$SCRIPT_DIR/apk_src"
OUT_DIR="$REPO_ROOT/shadow_data/apk_build"
DIST_DIR="$REPO_ROOT/dist"
KEY_DIR="$REPO_ROOT/shadow_data/android_keystore"

SDK_ROOT="${ANDROID_SDK_ROOT:-/opt/android-sdk}"
BUILD_TOOLS="${ANDROID_BUILD_TOOLS:-$SDK_ROOT/build-tools/35.0.0}"
PLATFORM_JAR="${ANDROID_PLATFORM_JAR:-$SDK_ROOT/platforms/android-35/android.jar}"

AAPT2="$BUILD_TOOLS/aapt2"
D8="$BUILD_TOOLS/d8"
ZIPALIGN="$BUILD_TOOLS/zipalign"
APKSIGNER="$BUILD_TOOLS/apksigner"

for tool in "$AAPT2" "$D8" "$ZIPALIGN" "$APKSIGNER" "$PLATFORM_JAR" "$(command -v javac)" "$(command -v keytool)"; do
  if [ ! -e "$tool" ]; then
    echo "ERROR: Required tool missing: $tool" >&2
    exit 1
  fi
done

rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR/compiled_res" "$OUT_DIR/gen" "$OUT_DIR/classes" "$OUT_DIR/dex" "$DIST_DIR" "$KEY_DIR"

echo "[1/6] Compiling Android resources..."
"$AAPT2" compile --dir "$SRC_DIR/res" -o "$OUT_DIR/compiled_res/res.zip"

echo "[2/6] Linking APK skeleton and generating R.java..."
"$AAPT2" link \
  -I "$PLATFORM_JAR" \
  --manifest "$SRC_DIR/AndroidManifest.xml" \
  --java "$OUT_DIR/gen" \
  -o "$OUT_DIR/base.apk" \
  "$OUT_DIR/compiled_res/res.zip" \
  --auto-add-overlay

echo "[3/6] Compiling Java sources..."
javac -source 8 -target 8 -Xlint:-options \
  -bootclasspath "$PLATFORM_JAR:$BUILD_TOOLS/core-lambda-stubs.jar" \
  -classpath "$PLATFORM_JAR" \
  -d "$OUT_DIR/classes" \
  "$OUT_DIR/gen/ai/shadowcore/companion/R.java" \
  "$SRC_DIR/src/ai/shadowcore/companion/MainActivity.java"

echo "[4/6] Converting bytecode to DEX..."
"$D8" --min-api 26 --lib "$PLATFORM_JAR" --output "$OUT_DIR/dex" $(find "$OUT_DIR/classes" -name '*.class')

echo "[5/6] Packaging & aligning APK..."
cp "$OUT_DIR/base.apk" "$OUT_DIR/unsigned.apk"
zip -q -j -u "$OUT_DIR/unsigned.apk" "$OUT_DIR/dex/classes.dex"
"$ZIPALIGN" -f -p 4 "$OUT_DIR/unsigned.apk" "$OUT_DIR/aligned.apk"

KEYSTORE="$KEY_DIR/shadow_local_release.jks"
PASS="${SHADOW_KEYSTORE_PASS:-shadow_local_build_change_me}"
if [ ! -f "$KEYSTORE" ]; then
  echo "  Generating local signing keystore in $KEYSTORE (gitignored)..."
  keytool -genkeypair -v \
    -keystore "$KEYSTORE" \
    -alias shadow_companion \
    -keyalg RSA -keysize 2048 -validity 3650 \
    -storepass "$PASS" -keypass "$PASS" \
    -dname "CN=SHADOW-CORE-AI Local Build,O=SelfHosted,C=IN" >/dev/null 2>&1
fi

FINAL_APK="$DIST_DIR/shadow-core-ai-v3.3.0-companion.apk"
echo "[6/6] Signing & verifying APK..."
"$APKSIGNER" sign \
  --ks "$KEYSTORE" \
  --ks-key-alias shadow_companion \
  --ks-pass "pass:$PASS" \
  --key-pass "pass:$PASS" \
  --out "$FINAL_APK" \
  "$OUT_DIR/aligned.apk"

"$APKSIGNER" verify --verbose "$FINAL_APK" | head -n 12
ls -lh "$FINAL_APK"
echo "APK successfully built & verified: $FINAL_APK"
