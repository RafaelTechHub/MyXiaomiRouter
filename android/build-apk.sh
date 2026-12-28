#!/bin/sh
set -eu
cd "$(dirname "$0")"
. ./qr-library.sh
tools="$ANDROID_HOME/build-tools/35.0.0"
android="$ANDROID_HOME/platforms/android-35/android.jar"
src=app/src/main
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
mkdir -p "$out/classes" "$out/dex" out
"$tools/aapt2" compile --dir "$src/res" -o "$out/res.zip"
sed 's/<manifest /<manifest package="com.rafaeltechhub.myxiaomirouter" /' "$src/AndroidManifest.xml" > "$out/AndroidManifest.xml"
"$tools/aapt2" link -A "$src/assets" -I "$android" --manifest "$out/AndroidManifest.xml" --min-sdk-version 26 --target-sdk-version 35 --version-code 18 --version-name 0.18.0 -o "$out/app.apk" "$out/res.zip"
javac --release 8 -encoding UTF-8 -cp "$android:out/zxing.jar" -d "$out/classes" $(find "$src/java" -name '*.java')
jar cf "$out/app.jar" -C "$out/classes" .
"$tools/d8" --min-api 26 --lib "$android" --output "$out/dex" "$out/app.jar" out/zxing.jar
zip -qj "$out/app.apk" "$out/dex/classes.dex"
"$tools/zipalign" -f 4 "$out/app.apk" "$out/aligned.apk"
key="$HOME/.android/debug.keystore"
mkdir -p "$HOME/.android"
if [ ! -f "$key" ]; then
    keytool -genkeypair -keystore "$key" -storepass android -keypass android -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 -dname 'CN=Android Debug,O=Android,C=US'
fi
apk=out/MyXiaomiRouter-Android.apk
"$tools/apksigner" sign --ks "$key" --ks-key-alias androiddebugkey --ks-pass pass:android --out "$apk" "$out/aligned.apk"
"$tools/apksigner" verify --verbose "$apk"
"$tools/aapt" dump badging "$apk" | head -n 8
