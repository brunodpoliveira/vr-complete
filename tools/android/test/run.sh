#!/bin/sh
# The test of the course set import of the Android app. It needs a desktop Java only. Arguments: real set zip files to import too.
set -eu
cd "$(dirname "$0")"
out=$(mktemp -d "${TMPDIR:-/tmp}/course-set-test.XXXXXX")
trap 'rm -rf "$out"' EXIT
javac -d "$out" ../app/src/main/java/recomp/vr1/android/CourseSetImporter.java CourseSetImporterTest.java
java -cp "$out" recomp.vr1.android.CourseSetImporterTest "$@"
