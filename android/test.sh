#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p out/tests
. ./qr-library.sh
curl -fsSL https://repo.maven.apache.org/maven2/org/json/json/20240303/json-20240303.jar -o out/tests/json.jar
echo "3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed  out/tests/json.jar" | sha256sum -c -
src=app/src/main/java/com/rafaeltechhub/myxiaomirouter
cp="out/tests/json.jar:out/zxing.jar:$ANDROID_HOME/platforms/android-35/android.jar"
javac --release 8 -encoding UTF-8 -cp "$cp" -d out/tests "$src"/*.java tests/*.java
for file in tests/*Test.java; do
    name=$(basename "$file" .java)
    java -ea -cp "out/tests:$cp" "com.rafaeltechhub.myxiaomirouter.$name"
done
