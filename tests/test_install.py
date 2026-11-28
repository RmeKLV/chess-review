from install import pick_asset

NAMES = [
    "stockfish-android-arm64-universal.tar.gz",
    "stockfish-linux-arm64-universal.tar.gz",
    "stockfish-linux-riscv64-universal.tar.gz",
    "stockfish-linux-x86-64-universal.tar.gz",
    "stockfish-macos-universal.tar.gz",
    "stockfish-windows-arm64-universal.zip",
    "stockfish-windows-x86-64-universal.zip",
]


def test_pick_windows_x64():
    assert pick_asset(NAMES, "Windows", "AMD64") == "stockfish-windows-x86-64-universal.zip"


def test_pick_linux_x64_and_arm():
    assert pick_asset(NAMES, "Linux", "x86_64") == "stockfish-linux-x86-64-universal.tar.gz"
    assert pick_asset(NAMES, "Linux", "aarch64") == "stockfish-linux-arm64-universal.tar.gz"


def test_pick_mac_any_cpu():
    assert pick_asset(NAMES, "Darwin", "arm64") == "stockfish-macos-universal.tar.gz"


def test_pick_older_naming_prefers_avx2_over_risky_builds():
    old = ["stockfish-windows-x86-64-avx512.zip", "stockfish-windows-x86-64-avx2.zip", "stockfish-windows-x86-64.zip"]
    assert pick_asset(old, "Windows", "AMD64") == "stockfish-windows-x86-64-avx2.zip"


def test_pick_none_when_unsupported():
    assert pick_asset(NAMES, "Windows", "riscv") is None
