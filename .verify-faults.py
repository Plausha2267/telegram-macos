import pathlib, re, subprocess, sys

base_sha = sys.argv[1]
cid = sys.argv[2]
repo = pathlib.Path(".").resolve()
pkg = repo / "packages/PlatformServices"
src = pkg / "Sources/PlatformServices/DesktopStatusItem.swift"
orig_src = src.read_text()

tests_root = pkg / "Tests"
after_files = {
    "checks": tests_root / "DesktopTestFixtures/StatusItemChecks.swift",
    "linux": tests_root / "PlatformLinuxTests/LinuxStatusItemTests.swift",
    "windows": tests_root / "PlatformWindowsTests/WindowsStatusItemTests.swift",
}
saved_after = {k: v.read_text() for k, v in after_files.items()}

faults = [
    ("ignore_stale_attempt",
     "guard self?.attempt == id else { return }",
     "guard self != nil else { return }"),
    ("skip_removed_guard",
     "guard !removed else { return nil }",
     "let _ = removed"),
    ("flush_on_reject",
     "self?.registered = accepted ? descriptor : nil",
     "self?.registered = descriptor"),
]

def run_one(suite):
    r = subprocess.run(
        ["docker", "exec", cid, "swift", "test", "--skip-build",
         "--package-path", "packages/PlatformServices", "--filter", suite],
        capture_output=True, text=True
    )
    out = r.stdout + "\n" + r.stderr
    print(f"--- {suite} rc={r.returncode} ---", flush=True)
    for line in out.splitlines():
        if any(k in line for k in ["Test Suite", "failed", "Executed ", "Fatal", "fatal", "trap", "error:", "Crash", "Segmentation", "Stack"]):
            print("  " + line[:220], flush=True)

def build_tests():
    r = subprocess.run(
        ["docker", "exec", cid, "swift", "build", "--build-tests",
         "--package-path", "packages/PlatformServices"],
        capture_output=True, text=True
    )
    assert r.returncode == 0, f"build failed:\n{r.stderr[-600:]}"

def run_diag(label):
    print(f"\n=== {label} ===", flush=True)
    for name, old, new in faults:
        print(f"\n### FAULT: {name} ###", flush=True)
        src.write_text(orig_src.replace(old, new, 1))
        try:
            build_tests()
            run_one("LinuxStatusItemTests")
            run_one("WindowsStatusItemTests")
        finally:
            src.write_text(orig_src)

try:
    run_diag("AFTER")
    after_files["checks"].unlink()
    for key, path in [
        ("linux", "packages/PlatformServices/Tests/PlatformLinuxTests/LinuxStatusItemTests.swift"),
        ("windows", "packages/PlatformServices/Tests/PlatformWindowsTests/WindowsStatusItemTests.swift"),
    ]:
        after_files[key].write_text(subprocess.check_output(["git", "show", f"{base_sha}:{path}"], text=True))
    run_diag("BEFORE")
finally:
    src.write_text(orig_src)
    for k, v in saved_after.items():
        after_files[k].write_text(v)
