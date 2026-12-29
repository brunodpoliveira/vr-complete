# How to make a release

A release of vr-complete has four packages: Windows, Linux, Mac (Apple silicon) and Android. Each package has the program and the license notices. Each one but the Android package has the packed course builder. A package has no game data.

The release workflow of the runtime (`.github/workflows/release.yml`) builds the packages of the upstream project. Its jobs run only in `svera/model1-recomps`, so a release of this repository gets only the packages that this procedure makes.

## The steps

1. Make sure that the branch `vr-complete` is pushed and that its tests pass.
2. Pack the three course builders and the two packages:

   ```sh
   M1_VERSION=vr-complete-vX.Y.Z /home/pc/vr-sets/tools/rel-repack.sh
   ```

   The Linux builder is packed in a Debian 11 container, so that it runs on older systems. The Linux package needs Docker and the Steam Runtime image.
3. Test each package from an empty folder:
   - Linux: `/home/pc/vr-sets/tools/rel-linux-run.sh` builds all packs from the discs with the packaged builder (about 70 minutes).
   - Windows: start the program under Proton's Wine, and build a pack with the packaged builder.
4. Scan each package for game data: no `.zip` of a game, no disc image, no ROM file.
5. The Mac package (Apple silicon, GitHub issue 13): on GitHub, open **Actions > Mac package > Run workflow**, select the branch `vr-complete`, and give the version `vr-complete-vX.Y.Z`. The run takes no game data, so it cannot build a course set. Download its file, and name it `vr-complete-X.Y.Z-mac-arm64.zip`.
6. The Android package: on GitHub, open **Actions > Android package > Run workflow**, with the same branch and version. With the four signing secrets of the repository (see `.github/workflows/android.yml`), it makes a release package. Without them, it makes a debug package: a debug package of another run cannot update it on a phone. A phone cannot build a course set, so the app imports a zip file of a folder in `packs`. Name the file `vr-complete-X.Y.Z-android-arm64.apk`. While no person tests these two packages, the notes of the release say that they are not tested (the project owner, 2026-12-28).
7. Copy the two packages with the names `vr-complete-X.Y.Z-windows.zip` and `vr-complete-X.Y.Z-linux.tar.gz`.
8. Make the release with the tag `vr-complete-vX.Y.Z`. Releases 0.1.0 and 0.1.1 were pre-releases. From 0.2.0, a release for players is a normal release (do not use `--prerelease`):

   ```sh
   gh release create vr-complete-vX.Y.Z --repo brunodpoliveira/vr-complete --target vr-complete \
     --title "vr-complete X.Y.Z" --notes-file NOTES.md vr-complete-X.Y.Z-windows.zip vr-complete-X.Y.Z-linux.tar.gz \
     vr-complete-X.Y.Z-mac-arm64.zip vr-complete-X.Y.Z-android-arm64.apk
   ```

The tag name starts with `vr-complete-`, because the tags of the runtime (`v0.9.3`, `v0.10.0`) are in this repository too.

## The notes of a release

From 0.5.0 the notes are short: a player reads only what is new (GitHub issue 4, the suggestion of its reporter). The notes say:

- what is new since the last release, and the corrections, each in one or two lines,
- that the program builds the packs again by itself, when a pack version goes up,
- a link to README.md for how to play, what the player needs, the known faults and the credits,
- that the work was made with an AI coding assistant, and that it is an unofficial fan project.

README.md keeps the rest. Before a release, make sure that its "Known faults" list is current.
