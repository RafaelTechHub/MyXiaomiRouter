#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p out/tests
curl -fsSL https://repo.maven.apache.org/maven2/org/json/json/20240303/json-20240303.jar -o out/tests/json.jar
echo "3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed  out/tests/json.jar" | sha256sum -c -
src=app/src/main/java/com/rafaeltechhub/myxiaomirouter
javac --release 8 -encoding UTF-8 -cp out/tests/json.jar -d out/tests "$src/RouterClient.java" "$src/Snapshot.java" "$src/PhoneTest.java" tests/ClientTest.java
java -ea -cp out/tests:out/tests/json.jar com.rafaeltechhub.myxiaomirouter.ClientTest
