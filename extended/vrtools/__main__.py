import sys

# vr-complete (GitHub issue 6): the first line of a build's report, before the imports, so the program tells a builder
# that started from one that stopped before its Python ran (an emulator wrote only its own lines in the report).
if __name__ == "__main__" and sys.argv[1:2] == ["build"]:
    print("progress: the builder started", flush=True)

from vrtools.cli import main

# (guarded: the build's worker processes import this module again; vr-complete, docs/ROADMAP.md M4)
if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()   # (a packed build's worker processes start through here)
    raise SystemExit(main())
