"""Keep python -m pybgproutesapi compatible with the shared CLI."""

from bgproutes_auth.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
