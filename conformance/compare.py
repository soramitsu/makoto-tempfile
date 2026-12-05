"""Compare native named staging and no-clobber publication with Rust tempfile 3.27.0."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import os
import stat
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
LIMIT = 32 * 1024 * 1024


def build_reference(deps, work):
    for dependency in sorted(deps.glob("tempfile-*.d"), key=lambda p: -p.stat().st_mtime):
        crate = deps / ("lib" + dependency.stem + ".rlib")
        if crate.exists() and "/tempfile-3.27.0/src/" in dependency.read_text():
            binary = work / "stock"
            subprocess.run(["rustc", "--edition=2024", HERE / "reference.rs", "--extern",
                            f"tempfile={crate}", "-L", f"dependency={deps}", "-o", binary], check=True)
            return binary
    raise ValueError(f"missing linked tempfile 3.27.0 in {deps}")


def inspect(folder):
    result = {}
    for f in sorted(folder.rglob("*")):
        name = str(f.relative_to(folder))
        if f.is_symlink():
            result[name] = ("symlink", os.readlink(f))
        elif f.is_dir():
            result[name] = ("directory",)
        else:
            result[name] = ("file", stat.S_IMODE(f.stat().st_mode), hashlib.sha256(f.read_bytes()).hexdigest())
    return result


def run_case(binary, folder, case, n):
    folder.mkdir()
    stage = folder / ".pending"
    dst = folder / "published"
    sentinel = b"previous-original"
    if case == "existing":
        dst.write_bytes(sentinel)
    if case == "stale":
        stage.write_bytes(sentinel)
    if case in ("protected-destination", "protected-stage"):
        (folder / "old").write_bytes(sentinel)
        (dst if case == "protected-destination" else stage).symlink_to("old")
    if case == "stage-directory":
        stage.mkdir()
    if case == "destination-directory":
        dst.mkdir()
    if case == "missing-parent":
        dst = folder / "absent" / "published"
    if case == "same-name":
        dst = stage
    before = inspect(folder)
    code = subprocess.run([binary, stage, dst, str(n)]).returncode
    observed = inspect(folder)
    if case == "new":
        assert code == 0 and set(observed) == {"published"}
        assert dst.stat().st_size == n and observed["published"][1] == 0o600
        assert dst.read_bytes()[:257] == bytes((i ^ (i >> 8)) & 255 for i in range(min(257, n)))
    else:
        assert code == 1 and observed == before, (case, code, observed, before)
    return code, observed


def race(binary, work):
    work.mkdir()
    dst = work / "winner"
    stages = [work / f"staging-{i}" for i in range(8)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(lambda s: subprocess.run([binary, s, dst, "131073"]).returncode, stages))
    assert sorted(codes) == [0] + [1] * 7
    after = inspect(work)
    assert set(after) == {"winner"} and after["winner"][1] == 0o600
    return after


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kamotsu", type=Path, required=True)
    p.add_argument("--rust-deps", type=Path, required=True)
    args = p.parse_args()
    subprocess.run([args.kamotsu.resolve(strict=True), "--package", HERE, "build"], check=True)
    native = HERE / "target/debug/tempfile_probe"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        rust = build_reference(args.rust_deps.resolve(strict=True), root)
        cases = [("new", n) for n in (0, 1, 257, 65536, 16777216, 16801224, LIMIT)]
        cases += [(case, 301) for case in ("existing", "stale", "protected-destination",
                  "protected-stage", "stage-directory", "destination-directory", "missing-parent")]
        cases += [("oversize", LIMIT + 1)]
        for i, (case, n) in enumerate(cases):
            stock = run_case(rust, root / f"stock-{i}", case, n)
            tested = run_case(native, root / f"native-{i}", case, n)
            assert stock == tested, (case, n, tested, stock)
            print(case, n, "matched", flush=True)
        run_case(native, root / "same-name", "same-name", 123)
        assert race(native, root / "native-race") == race(rust, root / "stock-race")
        print(f"{len(cases)} publication and refusal comparisons plus an eight-writer race matched. Same-path publication was refused before staging.")


if __name__ == "__main__":
    main()
