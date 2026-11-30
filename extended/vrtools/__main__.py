from vrtools.cli import main

# (guarded: the build's worker processes import this module again; vr-complete, docs/ROADMAP.md M4)
if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()   # (a packed build's worker processes start through here)
    raise SystemExit(main())
