#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
sdk="${ANDROID_HOME:?Android SDK missing}"
tools="$sdk/build-tools/35.0.0"
jar="$sdk/platforms/android-35/android.jar"
src=android/app/src/main
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
mkdir -p "$out/classes" "$out/dex" dist
# Compile and run the platform-independent navigation policy regression.
javac --release 8 -d "$out/tests" "$src/java/com/wealthintel/android/NavigationPolicy.java" android/sdk-test/NavigationCheck.java
java -cp "$out/tests" com.wealthintel.android.NavigationCheck
# Package resources using only SDK tools; no remote Maven dependencies.
sed 's|<manifest xmlns:android="http://schemas.android.com/apk/res/android">|<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.wealthintel.android" android:versionCode="1" android:versionName="0.1.0-beta"><uses-sdk android:minSdkVersion="26" android:targetSdkVersion="35"/>|' "$src/AndroidManifest.xml" > "$out/AndroidManifest.xml"
"$tools/aapt2" compile --dir "$src/res" -o "$out/resources.zip"
"$tools/aapt2" link -I "$jar" --manifest "$out/AndroidManifest.xml" -o "$out/unsigned.apk" "$out/resources.zip"
javac --release 8 -cp "$jar" -d "$out/classes" $(find "$src/java" -name '*.java')
"$tools/d8" --lib "$jar" --min-api 26 --output "$out/dex" $(find "$out/classes" -name '*.class')
(cd "$out/dex" && zip -q "$out/unsigned.apk" classes.dex)
"$tools/zipalign" -f 4 "$out/unsigned.apk" "$out/aligned.apk"
keytool -genkeypair -keystore "$out/debug.keystore" -storepass android -keypass android -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 -dname 'CN=Android Debug,O=Android,C=US' -noprompt
"$tools/apksigner" sign --ks "$out/debug.keystore" --ks-pass pass:android --key-pass pass:android --out dist/WealthIntel-Android-beta.apk "$out/aligned.apk"
"$tools/apksigner" verify --verbose dist/WealthIntel-Android-beta.apk
"$tools/aapt" dump badging dist/WealthIntel-Android-beta.apk
(cd dist && sha256sum WealthIntel-Android-beta.apk > WealthIntel-Android-beta.apk.sha256)
