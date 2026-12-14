# Contributing

Open an issue with a reproducible fixture, expected behavior, actual behavior, and Python/Git versions. Do not upload secrets or proprietary source.

Create a focused feature or fix branch from main. Add regression tests before changing behavior. Run:

    python -m unittest discover -s tests -v
    python examples/demo.py

Submit a PR explaining the user problem, evidence, limitations and compatibility impact. Keep runtime dependencies at zero unless justified. Never claim functional verification based on static checks alone. Contributions are MIT licensed.
