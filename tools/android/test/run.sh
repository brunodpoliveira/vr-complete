#!/bin/sh
# The tests of the course set import and of the touch layout of the Android app. They need a desktop Java only. Arguments: real set zip files to import too.
set -eu
cd "$(dirname "$0")"
out=$(mktemp -d "${TMPDIR:-/tmp}/course-set-test.XXXXXX")
trap 'rm -rf "$out"' EXIT
java_dir=../app/src/main/java/recomp/vr1/android
javac -d "$out" $java_dir/TouchLayout.java TouchLayoutTest.java
java -cp "$out" recomp.vr1.android.TouchLayoutTest
javac -d "$out" $java_dir/CourseSetImporter.java CourseSetImporterTest.java
java -cp "$out" recomp.vr1.android.CourseSetImporterTest "$@"
