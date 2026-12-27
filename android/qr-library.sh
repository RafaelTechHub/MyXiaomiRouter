#!/bin/sh
mkdir -p out
if [ ! -f out/zxing.jar ]; then
    curl -fsSL https://repo.maven.apache.org/maven2/com/google/zxing/core/3.5.3/core-3.5.3.jar -o out/zxing.jar
fi
echo "8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82  out/zxing.jar" | sha256sum -c -
