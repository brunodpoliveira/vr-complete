package recomp.vr1.android;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import java.util.zip.ZipInputStream;

/**
 * Copies a course set (a zip file of one folder of the desktop program's "packs" folder) into the packs folder of the app.
 * The builder of the sets is a desktop program, so a phone gets its sets this way. It has no Android class: a desktop Java
 * runs its test (tools/android/test/CourseSetImporterTest.java).
 */
final class CourseSetImporter {
    // The sets that the program knows (course_packs::NAMES in src/host/main.cpp).
    static final List<String> NAMES = Arrays.asList("unified", "saturn", "ps2", "arcade32x", "custom", "circuits");
    private static final List<String> FILES = Arrays.asList("vr.zip", "model1io.zip", "pack-version.txt", "build-report.txt");
    private static final long LARGEST = 512L << 20;   // (a set has 13 to 25 MB)

    private CourseSetImporter() {}

    /** Imports the zip and returns the name of the set. The saves and the best times of a set that is there already stay. */
    static String run(InputStream zip, String fileName, File packs) throws IOException {
        File staging = new File(packs, ".import");
        delete(staging);
        try {
            String name = null;
            long total = 0;
            try (ZipInputStream input = new ZipInputStream(zip)) {
                ZipEntry entry;
                byte[] buffer = new byte[65536];
                while ((entry = input.getNextEntry()) != null) {
                    if (entry.isDirectory()) continue;
                    String[] path = entry.getName().replace('\\', '/').split("/");
                    String file = path[path.length - 1];
                    boolean picture = path.length > 1 && path[path.length - 2].equals("backdrops")
                            && file.toLowerCase(Locale.ROOT).endsWith(".png");
                    if (!picture && !FILES.contains(file)) continue;   // (saves, and files that are not of a set)
                    int above = path.length - (picture ? 3 : 2);
                    String folder = above >= 0 ? path[above] : "";
                    if (file.equals("vr.zip")) {
                        if (new File(staging, "vr.zip").exists())
                            throw new IOException("This zip file has more than one course set. Make a zip file of one set.");
                        name = folder;
                    }
                    File target = picture ? new File(new File(staging, "backdrops"), file) : new File(staging, file);
                    File parent = target.getParentFile();
                    if (!parent.isDirectory() && !parent.mkdirs()) throw new IOException("Cannot create " + parent);
                    try (OutputStream output = new FileOutputStream(target)) {
                        int count;
                        while ((count = input.read(buffer)) != -1) {
                            total += count;
                            if (total > LARGEST) throw new IOException("This zip file is too large for a course set.");
                            output.write(buffer, 0, count);
                        }
                    }
                }
            }
            File set = new File(staging, "vr.zip");
            if (name == null) throw new IOException("This is not a course set. Choose a zip file of a set folder, such as "
                    + "packs/unified from the data folder of the desktop program.");
            try (ZipFile check = new ZipFile(set)) {
                if (check.size() == 0) throw new IOException("empty");
            } catch (IOException e) {
                throw new IOException("The vr.zip file of this course set is damaged. Make the zip file again.");
            }
            name = setName(name, fileName);
            File target = new File(packs, name);
            if (!target.isDirectory() && !target.mkdirs()) throw new IOException("Cannot create " + target);
            // vr.zip is the last one: a set without it does not count as built.
            File old = new File(target, "vr.zip");
            if (old.exists() && !old.delete()) throw new IOException("Cannot replace " + old);
            delete(new File(target, "backdrops"));
            for (String file : new String[] {"courses.txt", "pack-version.txt", "build-report.txt", "model1io.zip"})
                delete(new File(target, file));
            for (String file : new String[] {"backdrops", "pack-version.txt", "build-report.txt", "model1io.zip", "vr.zip"}) {
                File from = new File(staging, file);
                if (from.exists() && !from.renameTo(new File(target, file))) throw new IOException("Cannot move " + file);
            }
            return name;
        } finally {
            delete(staging);
        }
    }

    // The folder in the zip names the set. A zip of the files alone: the name of the zip file does.
    private static String setName(String folder, String fileName) throws IOException {
        if (NAMES.contains(folder)) return folder;
        String lower = fileName == null ? "" : fileName.toLowerCase(Locale.ROOT);
        for (String name : NAMES) if (lower.startsWith(name)) return name;
        throw new IOException("Cannot see which course set this is. Name the zip file after its folder: "
                + String.join(".zip, ", NAMES) + ".zip.");
    }

    private static void delete(File file) throws IOException {
        File[] children = file.listFiles();
        if (children != null) for (File child : children) delete(child);
        if (file.exists() && !file.delete()) throw new IOException("Cannot remove " + file);
    }
}
