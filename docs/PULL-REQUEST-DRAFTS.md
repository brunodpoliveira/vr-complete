# Pull request drafts

Read the table first. Then read each text in its block, and say which ones go out.

State on 2026-11-30, 23:30: the project owner approved the texts, and E1, R1 and the two hello messages went out as they are here. `docs/PULL-REQUESTS.md`, "What went out", has the links. R2 waits for the answer of the author of the runtime. The steps 1 to 6 of "The commands" are done.

When I made this file, I sent nothing: no fork existed, I pushed no branch and I posted no message. I made it on 2026-11-30, after `docs/PULL-REQUESTS.md`.

## What goes out

| Item | Target | Local branch | Where it is | State of the proof |
| --- | --- | --- | --- | --- |
| E1: keep the nearest palette entry of each colour | `ppeltriaux/virtua-racing-extended`, branch `main` | `faster-colour-search` | `/home/pc/vr-sets/pr-work/virtua-racing-extended` | Proved here for the two sets: the same bytes. The time is measured for the PS2 set. |
| R1: the job count of the Windows package script | `svera/model1-recomps`, branch `main` | `win-package-job-count` | `/home/pc/vr-sets/pr-work/model1-recomps` | The shell lines are checked on Linux. The full package build on this branch did not run. |
| R2: the course cursor for an Extended wheel. **Ask first.** | `svera/model1-recomps`, branch `vr-extended` (pull request 42) | `extended-wheel-cursor` | `/home/pc/vr-sets/pr-work/m1-r2` | The test without a ROM is built and passes on the branch. The game did not run on the branch. |
| Hello to the author of the runtime | A comment in issue 44 of `svera/model1-recomps` | none | `/home/pc/vr-sets/pr-work/messages/hello-runtime.md` | A text only |
| Hello to the author of the builder | A comment in issue 2 of `ppeltriaux/virtua-racing-extended` | none | `/home/pc/vr-sets/pr-work/messages/hello-builder.md` | A text only |

Each branch starts at the head of its target of 2026-11-30: `57e9bcd` for the builder, `ef3a386` for `main` of the runtime, and `20b7981` for `vr-extended`.

### The commits are not made

- Each change is staged on its branch. I did not commit it.
- The reason: the git configuration of this repository has a name and a private mail address. It has no noreply address, and I did not invent one.
- A commit keeps its mail address in public. So set the noreply address of the GitHub account first (GitHub, **Settings > Emails**). The commands are at the end.
- The commit messages are in `/home/pc/vr-sets/pr-work/messages/`, and each change is also a patch file in `/home/pc/vr-sets/pr-work/patches/`.

### The form that each repository expects

- Neither repository has contribution rules or a pull request template.
- The runtime: each of its 47 pull requests is from its author. The last merged ones have a title that is the commit subject, in the past tense, and no body. Its tests run on a pull request and need no ROM.
- The builder: it has no pull request, open or closed. Its commits have one long subject line that describes the change. Its commits also have a `Co-Authored-By` line for Claude.
- So each draft has a short body with four parts: what changes, the test, what was not tested, and the AI note.

## E1: the pull request for the builder

Title:

```text
assign_colours keeps each colour's nearest palette entry (the PS2 set builds faster, with the same bytes)
```

Body:

```markdown
This is one small step for issue 4 (the conversion takes a long time).

## What changes

`assign_colours` calls `nearest` for each quad, and `nearest` scans the whole palette. The quads of a course share a few hundred colours. With this change, `assign_colours` keeps the answer for each colour, for each palette.

`nearest` depends only on the palette entries and the colour. So each answer is the same as before, and the built set does not change.

One file changes: `vrtools/convert/geometry.py`, 14 lines added and 1 removed.

## Tested

One PC: x86-64, 4 cores, Linux, Python 3.14, numpy 2.3. Each build was one process at low priority, and other programs ran at the same time.

The second set (`vrtools build --pack ps2`), one build of each tree:

| Tree | Wall time | CPU time (user) |
| --- | --- | --- |
| `main` at `57e9bcd` | 15 min 51 s | 13 min 57 s |
| This branch | 9 min 29 s | 8 min 29 s |

- The two PS2 sets are equal, file by file. Each of the 50 files in `vr.zip`, `model1io.zip` and `m1comm.zip` has the same SHA-256. The two build reports are equal too.
- The first set (the Saturn courses) from this branch is equal to the set that I built from v0.5 on the same PC before, in each of its 50 files. I did not measure its time before and after.

## Not tested

- `pytest`. It is not installed on this PC, so the test workflow of this pull request is its first run.
- MAME. I did not start the built sets, because their bytes are equal to the sets of `main`.
- Another processor type or another system. Issue 5 says that the bytes of a set can change with them.

I made this change with an AI coding assistant (Claude Code).
```

Commit message:

```text
assign_colours keeps each colour's nearest palette entry (the PS2 set builds faster, with the same bytes)

nearest() scanned the whole palette for each quad, and a course's quads
share a few hundred colours. assign_colours now keeps the answer for each
colour, for each palette. nearest() depends on the palette and the colour
only, so the answers are the same.

On one 4-core PC the PS2 set builds in 8.5 minutes of CPU time, not 14.
The PS2 set and the Saturn set are byte for byte the same as before.

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>
```

The proof, in full:

- Two builds of the PS2 set ran here, one after the other, each as one process with `nice -n 15`. The owner played on the computer at the same time.
- The unchanged builder (`main`, `57e9bcd`): 951 s of wall time and 837 s of CPU time.
- The branch: 569 s of wall time and 509 s of CPU time. That is 39 % less CPU time.
- `compare-sets.py` gives 50 equal files of 50 for the two sets, and 0 different. It compares the SHA-256 of each file in the three archives.
- The set of the unchanged builder is also equal to the reference set in `/home/pc/vr-sets/ps2/mame`, in 50 files of 50.
- The two build reports are equal.
- The Saturn set from the branch built in 3962 s of wall time and 2809 s of CPU time. It is equal to the reference set in `/home/pc/vr-sets/saturn/mame`, in 50 files of 50.
- That reference set is the build of v0.5 on this computer of 2026-11-29. I did not build the Saturn set from `main` again, so the body gives no time for it before the change.
- The logs are `/home/pc/vr-sets/logs/pr-e1-base.log`, `pr-e1-new.log` and `pr-e1-saturn.log`. The scripts are in `/home/pc/vr-sets/pr-work/`.
- `pytest` did not run: it is not installed here.
- Earlier numbers of the roadmap (13 to 16 minutes before, 10 after) are from another run. The body uses the numbers of this task only.

## R1: the pull request for the runtime

Title:

```text
Fixed the Windows package script's job count on Linux
```

Body:

```markdown
`tools/win/package.sh` calls `make -j$(sysctl -n hw.ncpu)`. Linux has no `hw.ncpu`, so the line becomes `make -j` with no limit. On my Linux PC (4 cores, 15 GB) that build used all the memory, and the system stopped other programs.

I know that the header of the script says that it is for the Mac. This change only makes it safe on Linux too.

## What changes

- The job count comes from `JOBS`, then from `sysctl -n hw.ncpu` (macOS), then from `nproc` (Linux), then 2.
- The three builds of the script use that count: SDL, FreeType and the game. The SDL and FreeType builds had `-j8`.
- On macOS the game build gets the same count as before. The SDL and FreeType builds get the processor count, not 8.

## Tested on Linux

- `bash -n tools/win/package.sh` passes.
- The old line expands to `make -j`, because `sysctl -n hw.ncpu` fails there.
- The new lines give `-j4` on a PC with 4 cores, `-j3` with `JOBS=3`, and `-j2` for a value that is not a number or is 0.
- In my own tree, the script with the same job count lines built the Virtua Racing package with MinGW-w64 (`JOBS=2 bash tools/win/package.sh vr`).

## Not tested

- The full package build on this branch.
- macOS. I have no Mac.

I made this change with an AI coding assistant (Claude Code).
```

Commit message:

```text
Fixed the Windows package script's job count on Linux

tools/win/package.sh called "make -j$(sysctl -n hw.ncpu)". Linux has no
hw.ncpu, so that was "make -j" with no limit. The count now comes from
JOBS, then sysctl (macOS), then nproc (Linux), then 2.

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>
```

The proof, in full:

- `bash -n tools/win/package.sh` gives no fault on the branch.
- On this computer `sysctl -n hw.ncpu` fails, and the old line prints as `make -j` with no number.
- The new lines, run alone in a shell: no `JOBS` gives 4 (this PC has 4 cores), `JOBS=3` gives 3, `JOBS=abc` gives 2, and `JOBS=0` gives 2.
- The full package build ran on 2026-11-29 in this repository, with the same job count logic (commit `087a0fc`). It did not run on this branch: it is a heavy job, and it gets the sources of three libraries from the network.
- The body says "the system stopped other programs". The source is the note of that day: the memory ran out, and the kernel stopped the desktop app and a browser.
- No test ran on macOS.

## R2: the pull request for the Extended branch of the runtime (ask first)

Do not open this one before the author answers the hello message. Its base is his draft branch.

Title:

```text
Fixed the course cursor for VR Extended: Left and Right reach all ten courses
```

Body:

```markdown
The base of this pull request is the branch `vr-extended` (pull request 42), not `main`.

## The fault

On the course screen, Left and Right step a cursor, and the program sets the wheel to the middle of that choice. The cursor has the three places of the arcade wheel: the wheel values 128, 168 and 190. On the wheel of Extended v0.3 these values are entries 5, 7 and 8 of the ten. So a pad or the keys reach only Diablo Canyon, Pacific Coast and Surfers Oval. A user reported this in issue 43 and in issue 44.

## What changes

- `menu_steering` gets the bands of the Extended wheel: ten equal bands on the wheel reading, as in `select.py` of the Extended builder.
- With an Extended program (`is_extended_program`), the cursor has one place for each of the ten courses, at the middle of the band of that course.
- The arcade wheel, the initials and the steering in a race do not change.
- The band code also accepts a wheel that shows the middle 6 of 10 entries. That is the wheel of the PS2 set of Extended v0.5. This branch does not load that set, so nothing uses it yet.

Files: `src/games/vr/controls.h`, `src/games/vr/host.cpp` (5 lines), `tests/games/vr/profile_test.cpp`.

## Tested

- `make build/bin/vr_profile_test` builds on this branch (Linux, g++ 15), and the test passes. The make target `test-vr-profile` runs the same program.
- The test has a new part for the Extended wheel that needs no ROM. It checks the nine band thresholds of the builder, the middle of each band, and one tap for each course in both directions. It does this for a wheel with 10 of 10 entries and for a wheel with 6 of 10.
- In my own project the same cursor code runs in the game. A test there taps Right to the last course and Left to the first course on the course screen, and each tap selects the next course. It passed on sets with 10 and with 6 courses on the wheel, built with the builder of Extended v0.5.
- The band table of Extended v0.3 is the same as that of v0.5: I compared `select.py` of the two versions.

## Not tested

- A race start from the course screen with the Extended v0.3 set on this branch. I did not build that set.
- macOS, Windows and a real pad on this branch.

I made this change with an AI coding assistant (Claude Code).
```

Commit message:

```text
Fixed the course cursor for VR Extended: Left and Right reach all ten courses

On the course screen, Left and Right step a cursor. The cursor had the
three places of the arcade wheel, so a pad reached three of the ten
courses of an Extended set. With an Extended program it now has one
place for each course, at the middle of that course's wheel band.

vr_profile_test has a part for this wheel that needs no ROM.

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>
```

The proof, in full:

- The profile test of the runtime built on the branch: `make -j2 build/bin/vr_profile_test`, 50 compile steps, with `nice -n 15`. The program ended with exit code 0.
- The build has no `NDEBUG`, so each `assert` of the test is active. The result is in `/home/pc/vr-sets/logs/pr-r2-test.result.txt`.
- The new test part (`extended_wheel`) also passed alone, in a small program that has only `controls.h`.
- `host.cpp` compiled on the branch with `-fsyntax-only`. The full program `vr-native` was not built on the branch.
- A small program printed the three old cursor places: the wheel values 128, 168 and 190. On a wheel of ten they are entries 5, 7 and 8.
- The build report of the Saturn set names entries 5, 7 and 8: Diablo Canyon, Pacific Coast and Surfers Oval. These are the three courses in the user report of issue 44.
- The game itself did not run on the branch. The branch loads Extended v0.3 only, and no v0.3 set is on this computer.
- The test in the game is the cursor part of `vr_pack_link_test` of this repository (roadmap, M10 step 2). It did not run again in this task.
- The branch `vr-extended` is 14 commits behind `main`. If the author moves it to a new base, `controls.h` and `host.cpp` can need a new merge.

## The hello messages

Each message is in your voice. Change each sentence that is not yours before it goes out.

### To the author of the runtime

Place: a comment in [issue 44 of `svera/model1-recomps`](https://github.com/svera/model1-recomps/issues/44), "Add extra tracks and cars from 32X and PS2 versions".

- The issue is open and not locked. The author answered in it on 2026-11-19 and 2026-11-21. Its subject is what this project does.
- The repository has no Discussions. A new issue is the other possible place. The body of pull request R1 is too small a place for it, so that body stays technical.
- The message also asks the question for R2.

```markdown
Hello svera,

Thank you for model1-recomps. I started a project on top of it. It got this far only because of your hard work, and the work of Pascal Peltriaux on Virtua Racing Extended.

The project is vr-complete: https://github.com/brunodpoliveira/vr-complete

- It is your runtime with the Extended builder in the same tree. The program asks for the arcade set, the Saturn disc, the PS2 disc and optionally the 32X ROM. It then runs the builder by itself.
- It builds one set with 15 courses: 3 arcade, 7 Saturn, 3 PS2, and Highland and Sand Park from the 32X ROM. Only this program loads that set, because it is larger than the ROMs of the board.
- It also has first versions of new cars, a championship, linked play on the new courses, and custom tracks from an OBJ model.

The state: the repository is public, it has no release yet, and it is a work in progress. Most new parts are first versions. Their tests pass, and I did not drive all of them yet. The two 32X courses and the new cars have known faults.

I made it with an AI coding assistant (Claude Code). I direct the work and I test it by play. I tell you this plainly, because you may care.

Your `LICENSE` file is in the tree with no change, and my README credits you and Mr. Finster. Tell me if a credit or a license note is wrong.

I plan to send small corrections as pull requests. The first one is the job count of the Windows package script on Linux.

Two questions:

1. I have a patch for your `vr-extended` branch (pull request 42). With a pad, Left and Right reach only 3 of the 10 courses on the wheel. This is the report in issue 43 and in this issue. The patch gives the cursor one place for each course, with a test that needs no ROM. Do you want it as a pull request on that branch?
2. Do you want more of this project in model1-recomps, and in which form? Small pull requests, one feature at a time, or nothing: each answer is fine for me.

Thank you again.
```

### To the author of the builder

Place: a comment in [issue 2 of `ppeltriaux/virtua-racing-extended`](https://github.com/ppeltriaux/virtua-racing-extended/issues/2), "Virtua Racing Extended + Virtua Racing Recomp".

- The issue is open and not locked. The author of the runtime opened it, and its subject is the two projects together. So one comment there gets to the two authors.
- Issue 1 (the 32X courses) and issue 3 (new tracks from a 3D tool) are open too. The message names them. A comment in each of them is possible later, when those parts are ready.
- The repository has no Discussions.

```markdown
Hello Pascal,

Thank you for Virtua Racing Extended. I started a project on top of it and of model1-recomps. It got this far only because of your hard work, and the work of svera.

The project is vr-complete: https://github.com/brunodpoliveira/vr-complete

- It is the recomp runtime with your builder in the folder `extended/`. That folder is your v0.5 with my changes, and your `LICENSE` and README are in it. The program asks for the arcade set and the discs, and it runs the builder by itself.
- It adds one set with 15 courses: the 10 of your first set, your 3 PS2 courses, and first versions of Highland and Sand Park from the 32X ROM (the request in issue 1). MAME cannot run this set. It has files that are larger than the ROMs of the board, and only this program loads them.
- It also has first versions of new cars, of a linked race that votes for each course of the set, and of custom tracks from an OBJ model (near the request in issue 3).

The state: the repository is public, it has no release yet, and it is a work in progress. Most new parts are first versions. Their tests pass in the recomp runtime, not in MAME, and I did not drive all of them yet. Some have known faults.

I changed your builder for this, and your two sets stay as they are. On my computer, the Saturn set and the PS2 set from my tree are equal to the sets from your v0.5, file by file.

I made it with an AI coding assistant (Claude Code). I direct the work and I test it by play. I tell you this plainly, because you may care.

My README credits you. Tell me if a credit or a license note is wrong.

I plan to send small corrections as pull requests. The first one makes `assign_colours` keep the nearest palette entry of each colour. The PS2 set builds faster and its bytes do not change.

Two questions:

1. For issue 4, I also have a build that converts each Saturn course in a process of its own, with a cache. On my PC the Saturn set went from 45 minutes to 25, with the same bytes. It is a larger change. Do you want it as a pull request?
2. Do you want more of this project in your repository, and in which form? Much of it needs a set that MAME cannot run, so "no" is a fine answer.

Thank you again.
```

### Facts in the two messages, and their source

| Sentence | Source |
| --- | --- |
| The repository is public, with no release | The GitHub API on 2026-11-30: public, not a fork, 0 releases. |
| 15 courses, first versions, known faults | `docs/ROADMAP.md`: M6b, M7, M13 and the reports D1 to D5. |
| The Saturn set and the PS2 set are equal to the sets from v0.5 | The identity gates of the roadmap. A new build of the PS2 set and of the Saturn set in this task agrees. |
| 45 minutes to 25 for the Saturn set | `docs/ROADMAP.md`, M4. Not measured again in this task. |
| "I direct the work and I test it by play" | The roadmap has your drives and your reports. Change the sentence if it is not right. |

## The commands

Do not run a command before you approve its text. Each command is for the folder `/home/pc/vr-sets/pr-work`.

A fork is necessary for each target. `vr-complete` is public now, but it is not in the fork network of either repository, and GitHub opens a pull request only from that network. Your account has no repository with one of the two names today, so the forks get these names: `brunodpoliveira/virtua-racing-extended` and `brunodpoliveira/model1-recomps`.

1. Set the identity of the commits. Put the noreply address of your GitHub account in the first line.

   ```sh
   NOREPLY='PUT-THE-NOREPLY-ADDRESS-HERE'
   W=/home/pc/vr-sets/pr-work
   for d in virtua-racing-extended model1-recomps; do
     git -C $W/$d config user.name "Bruno Daniel"
     git -C $W/$d config user.email "$NOREPLY"
   done
   ```

2. Make the three commits. The changes are staged.

   ```sh
   git -C $W/virtua-racing-extended commit -F $W/messages/E1-commit.txt
   git -C $W/model1-recomps commit -F $W/messages/R1-commit.txt
   git -C $W/m1-r2 commit -F $W/messages/R2-commit.txt
   ```

3. Make the two forks. Each one is public.

   ```sh
   gh repo fork ppeltriaux/virtua-racing-extended --clone=false
   gh repo fork svera/model1-recomps --clone=false
   ```

4. Push the two branches that go out now.

   ```sh
   git -C $W/virtua-racing-extended remote add fork https://github.com/brunodpoliveira/virtua-racing-extended.git
   git -C $W/virtua-racing-extended push fork faster-colour-search
   git -C $W/model1-recomps remote add fork https://github.com/brunodpoliveira/model1-recomps.git
   git -C $W/model1-recomps push fork win-package-job-count
   ```

5. Open the two pull requests.

   ```sh
   gh pr create --repo ppeltriaux/virtua-racing-extended --base main \
     --head brunodpoliveira:faster-colour-search \
     --title "$(cat $W/messages/E1-pr-title.txt)" --body-file $W/messages/E1-pr-body.md
   gh pr create --repo svera/model1-recomps --base main \
     --head brunodpoliveira:win-package-job-count \
     --title "$(cat $W/messages/R1-pr-title.txt)" --body-file $W/messages/R1-pr-body.md
   ```

6. Post the two hello messages.

   ```sh
   gh issue comment 44 --repo svera/model1-recomps --body-file $W/messages/hello-runtime.md
   gh issue comment 2 --repo ppeltriaux/virtua-racing-extended --body-file $W/messages/hello-builder.md
   ```

7. Only after the author of the runtime says yes to R2: push its branch and open its pull request.

   ```sh
   git -C $W/model1-recomps push fork extended-wheel-cursor
   gh pr create --repo svera/model1-recomps --base vr-extended \
     --head brunodpoliveira:extended-wheel-cursor \
     --title "$(cat $W/messages/R2-pr-title.txt)" --body-file $W/messages/R2-pr-body.md
   ```

Notes on the commands:

- `m1-r2` is a work tree of the clone `model1-recomps`. So you push its branch from that clone, and step 1 sets its identity too.
- The `gh` program on this computer has the `repo` scope, which a fork and a pull request need. I read the scopes only.
- `svera/model1-recomps` is a fork of `mr-finster/vf1-recomp`. Thus keep `--repo svera/model1-recomps` in each command, or `gh` can select the parent repository.
- The texts in the blocks above and the files in `messages/` are the same. When you change a text here, change its file too.

## A check with the USA ROM of the 32X game

The project owner put the USA ROM on this computer during this task. None of the three drafts depends on a 32X ROM.

The note D1 in `docs/PULL-REQUESTS.md` had one open question: do our Japan offsets fit the disassembly, which uses the USA ROM? I made one comparison of the two ROM files, read only (`/home/pc/vr-sets/pr-work/usa-check.py`). It prints offsets and yes or no, and no ROM byte.

| Item | Japan ROM | USA ROM |
| --- | --- | --- |
| The road pointer table | 7692 | 742C. Each of its 10 pointers is equal. |
| The road grids and the road data | 14C000 to 1D0000 | The same offsets |
| The three routines that the note of the disassembly names | 764E, 76F2, 782E | 73E8, 748C, 75C8 |
| The first palette | 03A020 | 03A020 |
| The models of the Formula, the Stock car and the Prototype | 2BDAE2, 2BEA72, 2BF70C | 2BDAE6, 2BEA76, 2BF710: 4 bytes later |
| The line tables, the start grid pointer, the car value blocks | 19A04, 1402BA, 19824 | Not found with equal bytes |

- The range 170000 to 1D0000 is equal in the two ROM files, byte for byte. It has the road data of four courses.
- The blocks from 1D0000 to 1F0000 are not fully equal. The road data of Sand Park start there. I did not examine the difference.
- Only 7 of the 48 blocks of 64 KB are equal. So our reader, with its fixed Japan offsets, does not read the USA ROM as it is.
- For D1 this means: a note for the disassembly can give the USA offsets of the road tables and of the car models now. The last three tables need a search first.
- I did not start a larger study, and I did not change `docs/PULL-REQUESTS.md`.

## Open points for you

1. **The mail address of the commits.** Give the noreply address, or say that your normal address can be public. Then the three commits can be made.
2. **The `Co-Authored-By` line for Claude in each commit.** The commits of the builder have this line. The commits of the runtime do not. Keep it or remove it.
3. **The place of each hello message.** Issue 44 of the runtime and issue 2 of the builder, or a new issue in each repository.
4. **The order.** My proposal: the two pull requests first (E1 and R1), then the two hello messages on the same day.
5. **R2.** It waits for the answer of the author. Its question is in the hello message for the runtime.
6. **The sentence about you.** "I direct the work and I test it by play" is my text, not yours. Change it or remove it.
7. **The E1 commit subject.** The builder uses one long subject line. The draft has a short subject and a body. Say if you want the long form.
8. **The built sets of the proof.** They are in `/home/pc/vr-sets/pr-work/out/` (game data, outside this repository). Say when I can delete them.
