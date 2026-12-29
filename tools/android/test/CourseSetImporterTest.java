package recomp.vr1.android;

import java.io.*;
import java.nio.file.*;
import java.util.zip.*;

/** Run it with tools/android/test/run.sh. It needs a desktop Java only. */
public class CourseSetImporterTest {
    static byte[] zip(String... files) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        try (ZipOutputStream z = new ZipOutputStream(out)) {
            for (String f : files) {
                z.putNextEntry(new ZipEntry(f));
                z.write(f.endsWith("vr.zip") ? inner : f.getBytes());
                z.closeEntry();
            }
        }
        return out.toByteArray();
    }
    static byte[] inner = {};
    static String run(File packs, String name, byte[] data) {
        try { return CourseSetImporter.run(new ByteArrayInputStream(data), name, packs); } catch (IOException e) { return "error: " + e.getMessage(); }
    }
    static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

    public static void main(String[] args) throws IOException {
        File root = Files.createTempDirectory("course-set").toFile(), packs = new File(root, "packs");
        check(run(packs, "unified.zip", zip("unified/vr.zip")).contains("damaged"), "an empty vr.zip");
        inner = zip("epr-1.bin");
        check(run(packs, "x.zip", zip("unified/vr.zip", "unified/model1io.zip", "unified/pack-version.txt", "unified/nvram.sav",
                "unified/backdrops/a.png")).equals("unified"), "a zip of the folder");
        File set = new File(packs, "unified");
        check(new File(set, "vr.zip").isFile() && new File(set, "model1io.zip").isFile() && new File(set, "backdrops/a.png").isFile(), "its files");
        check(!new File(set, "nvram.sav").exists(), "no save comes from the zip");
        Files.write(new File(set, "nvram.sav").toPath(), new byte[] {1});
        Files.write(new File(set, "courses.txt").toPath(), new byte[] {1});
        check(run(packs, "Unified (1).zip", zip("vr.zip", "backdrops/b.png")).equals("unified"), "a zip of the files");
        check(new File(set, "nvram.sav").isFile() && !new File(set, "courses.txt").exists(), "the save stays, the course list goes");
        check(new File(set, "backdrops/b.png").isFile() && !new File(set, "backdrops/a.png").exists(), "the pictures of the new set");
        check(run(packs, "x.zip", zip("data\\packs\\ps2\\vr.zip")).equals("ps2"), "a Windows path");
        check(run(packs, "x.zip", zip("../../../vr.zip", "../../../backdrops/../../evil.png")).startsWith("error: Cannot see"), "a path out of the folder");
        check(run(packs, "x.zip", zip("unified/vr.zip", "ps2/vr.zip")).contains("more than one"), "two sets");
        check(run(packs, "x.zip", zip("readme.txt")).contains("not a course set"), "no set");
        check(run(packs, "x.zip", "text".getBytes()).contains("not a course set"), "no zip file");
        check(new File(set, "vr.zip").isFile() && !new File(packs, ".import").exists() && root.list().length == 1, "a failed import changes nothing");
        for (String path : args) {
            String name = CourseSetImporter.run(new FileInputStream(path), new File(path).getName(), packs);
            System.out.println(path + ": " + name + ", " + new File(packs, name + "/vr.zip").length() + " bytes");
        }
        try (java.util.stream.Stream<Path> all = Files.walk(root.toPath())) { all.sorted(java.util.Comparator.reverseOrder()).forEach(p -> p.toFile().delete()); }
        System.out.println("CourseSetImporterTest: ok");
    }
}
