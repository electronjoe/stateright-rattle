#!/usr/bin/env python3
"""Check both negative Stateright-TL documentation examples with the installed compiler."""

from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools"))
import build


def main():
    crates = build.crates()
    name = "test_doctests"
    deps = crates[name][2]
    with tempfile.TemporaryDirectory() as tmp:
        for case, expected in [
            ("set", "doesn't implement `LooseHash`"),
            ("bfs", "has no method `symmetry_fn`"),
        ]:
            crates[name] = HERE / "compile_fail" / case, True, deps
            code, text = build.build(crates, name, False, Path(tmp) / case)
            if not code or expected not in text:
                sys.exit(f"{case} expected a type error mentioning {expected}\n{text[-4000:]}")
            print(f"{case} rejected as expected")


if __name__ == "__main__":
    main()
