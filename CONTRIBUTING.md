# Contributing

Thanks for helping make H5 games ship cleaner.

- **False positive?** Open an issue with the smallest package shape that
  triggers it (a minimal `index.html` is perfect).
- **New rule?** A rule earns its place if it catches a real
  publish-blocking failure in a hosted container, can be detected
  statically, and has a one-line fix hint. Add it to
  `src/h5_shipcheck/checks.py`, a row in the README table, and a test.
- **Run tests:** `python3 -m unittest discover -s tests -v`
  (standard library only — please keep it that way).
- Keep the scanner read-only: never execute game code, never write
  into the scanned package.
