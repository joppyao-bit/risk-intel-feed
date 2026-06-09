#!/usr/bin/env python3
"""Mac Mini Safe Cleanup Tool - Diagnostic & Planning Only.

Production-safe tool for disk diagnostics and cleanup planning.
This version does NOT perform any real deletions.
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path


# ============================================================
# ANSI Colors
# ============================================================
class C:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    DIM = "\033[2m"


# ============================================================
# SAFETY: Protected paths - NEVER touch these
# ============================================================
HOME = Path.home()
PROTECTED_PATHS = [
    HOME / ".openclaw",
    HOME / ".claude",
    HOME / ".ssh",
    HOME / ".zshrc",
    HOME / ".bashrc",
    HOME / ".bash_profile",
    HOME / ".profile",
    HOME / ".zprofile",
    HOME / ".env",
    HOME / ".gnupg",
    HOME / "Library" / "Application Support" / "tidalab",
    HOME / ".ollama",
    HOME / ".cache" / "huggingface",
    HOME / ".cache" / "lm-studio",
    HOME / "models",
]

PROTECTED_PROCESS_NAMES = [
    "openclaw", "claude", "clash", "mihomo", "sing-box"
]


def is_protected(path: Path) -> bool:
    """Check if a path is protected."""
    path = path.resolve()
    for pp in PROTECTED_PATHS:
        try:
            pp_resolved = pp.resolve()
            if path == pp_resolved or pp_resolved in path.parents:
                return True
        except (OSError, ValueError):
            continue
    return False


# ============================================================
# Utility functions
# ============================================================
def human_size(nbytes: int) -> str:
    """Convert bytes to human-readable string."""
    if nbytes < 0:
        return "0 B"
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if abs(nbytes) < 1024.0:
            return f"{nbytes:.1f} {unit}"
        nbytes /= 1024.0
    return f"{nbytes:.1f} PB"


def run_cmd(cmd: list, timeout: int = 30) -> tuple:
    """Run a command, return (returncode, stdout, stderr)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except FileNotFoundError:
        return -1, "", f"Command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        joined = " ".join(cmd)
        return -2, "", f"Command timed out: {joined}"
    except Exception as e:
        return -3, "", str(e)


def dir_size(path: Path) -> int:
    """Get total size of a directory (logical/apparent size)."""
    total = 0
    try:
        for entry in path.rglob("*"):
            try:
                if entry.is_file() and not entry.is_symlink():
                    total += entry.stat().st_size
            except (OSError, PermissionError):
                pass
    except (OSError, PermissionError):
        pass
    return total


def file_disk_usage(path: Path) -> int:
    """Get actual disk usage of a file (handles sparse files correctly).
    Uses st_blocks * 512 which reflects real disk blocks allocated."""
    try:
        st = path.stat()
        return st.st_blocks * 512
    except (OSError, AttributeError):
        return 0


def file_logical_size(path: Path) -> int:
    """Get logical (apparent) size of a file."""
    try:
        return path.stat().st_size
    except OSError:
        return 0


def is_sparse_file(path: Path) -> bool:
    """Check if a file is sparse (disk usage much less than logical size)."""
    try:
        st = path.stat()
        disk = st.st_blocks * 512
        logical = st.st_size
        # Consider sparse if disk usage is less than 80% of logical size
        return logical > 0 and disk < (logical * 0.8)
    except (OSError, AttributeError):
        return False


def get_data_volume_info() -> dict:
    """Get disk info for the Data volume (where user files live).
    On macOS APFS, / is the read-only system snapshot;
    /System/Volumes/Data is where actual user data resides.
    Both share the same APFS container free space."""
    info = {"total": 0, "used": 0, "avail": 0, "capacity": "?", "source": "?"}
    # Try /System/Volumes/Data first (actual user data volume)
    rc, out, _ = run_cmd(["df", "-k", "/System/Volumes/Data"])
    if rc == 0:
        lines = out.split("\n")
        if len(lines) >= 2:
            parts = lines[1].split()
            if len(parts) >= 5:
                try:
                    info["total"] = int(parts[1]) * 1024
                    info["used"] = int(parts[2]) * 1024
                    info["avail"] = int(parts[3]) * 1024
                    info["capacity"] = parts[4]
                    info["source"] = "/System/Volumes/Data"
                except (ValueError, IndexError):
                    pass
    return info


def print_header(title: str):
    sep = "=" * 60
    print(f"\n{C.BOLD}{C.CYAN}{sep}{C.RESET}")
    print(f"{C.BOLD}{C.CYAN}  {title}{C.RESET}")
    print(f"{C.BOLD}{C.CYAN}{sep}{C.RESET}")


def print_check(name: str, status: bool, detail: str = ""):
    icon = f"{C.GREEN}\u2713{C.RESET}" if status else f"{C.RED}\u2717{C.RESET}"
    line = f"  {icon} {name}"
    if detail:
        line += f" {C.DIM}({detail}){C.RESET}"
    print(line)


# ============================================================
# DOCTOR command
# ============================================================
def cmd_doctor(args):
    """System health check - read-only diagnostics."""
    print_header("System Doctor - Health Check")
    print()

    # 1. OpenClaw gateway
    rc, out, _ = run_cmd(["pgrep", "-f", "openclaw"])
    pids = [p for p in out.split() if p] if rc == 0 else []
    print_check("OpenClaw gateway", len(pids) > 0, f"{len(pids)} process(es)")

    # 2. Claude CLI
    rc, out, _ = run_cmd(["which", "claude"])
    print_check("Claude CLI", rc == 0, out if rc == 0 else "not found")

    # 3. Claude processes
    rc, out, _ = run_cmd(["pgrep", "-f", "claude"])
    claude_pids = [p for p in out.split() if p] if rc == 0 else []
    print_check("Claude processes", True, f"{len(claude_pids)} running")

    # 4. Clash/mihomo/sing-box
    for name in ["clash", "mihomo", "sing-box"]:
        rc, out, _ = run_cmd(["pgrep", "-f", name])
        pids = [p for p in out.split() if p] if rc == 0 else []
        detail = f"{len(pids)} process(es)" if pids else "not running"
        print_check(f"{name}", len(pids) > 0, detail)

    # 5. SSH port 22
    rc, out, _ = run_cmd(["lsof", "-i", ":22", "-sTCP:LISTEN"])
    listening = rc == 0 and "LISTEN" in out
    print_check("SSH (port 22)", listening, "listening" if listening else "not listening")

    # 6. Docker
    rc, out, _ = run_cmd(["docker", "info"], timeout=10)
    print_check("Docker", rc == 0, "running" if rc == 0 else "not running or not installed")

    # 7. Disk free space (use Data volume, not system snapshot)
    vol_info = get_data_volume_info()
    if vol_info["avail"] > 0:
        avail_str = human_size(vol_info["avail"])
        used_str = human_size(vol_info["used"])
        cap = vol_info["capacity"]
        is_low = vol_info["avail"] < 20 * 1024 * 1024 * 1024  # < 20GB warning
        print_check("Disk space (Data volume)", not is_low,
                    f"{avail_str} free, {used_str} used, {cap} capacity")
    else:
        # Fallback to /
        rc, out, _ = run_cmd(["df", "-h", "/"])
        if rc == 0:
            lines = out.split("\n")
            if len(lines) >= 2:
                parts = lines[1].split()
                avail = parts[3] if len(parts) > 3 else "?"
                cap = parts[4] if len(parts) > 4 else "?"
                print_check("Disk space", True, f"{avail} available, {cap} used (system vol)")
        else:
            print_check("Disk space", False, "unable to check")

    # 8. Swap / memory pressure
    rc, out, _ = run_cmd(["sysctl", "vm.swapusage"])
    if rc == 0:
        print_check("Swap", True, out.replace("vm.swapusage: ", ""))
    else:
        print_check("Swap", False, "unable to check")

    rc, out, _ = run_cmd(["memory_pressure"])
    if rc == 0:
        for line in out.split("\n"):
            if "System-wide" in line or "pressure" in line.lower():
                print_check("Memory pressure", True, line.strip())
                break
    else:
        print_check("Memory pressure", False, "unable to check")

    # 9. Uptime
    rc, out, _ = run_cmd(["uptime"])
    if rc == 0:
        print_check("Uptime", True, out.strip())

    # 10. Top memory processes
    print(f"\n  {C.BOLD}Top 10 Memory Processes:{C.RESET}")
    rc, out, _ = run_cmd(["ps", "aux"])
    if rc == 0:
        lines = out.split("\n")
        procs = []
        for line in lines[1:]:
            parts = line.split(None, 10)
            if len(parts) >= 6:
                try:
                    rss = int(parts[5])
                    procs.append((rss, parts[10][:60] if len(parts) > 10 else "?"))
                except ValueError:
                    pass
        procs.sort(key=lambda x: x[0], reverse=True)
        for rss, cmd_name in procs[:10]:
            mem_mb = rss / 1024
            print(f"    {mem_mb:>8.1f} MB  {cmd_name}")
    print()


# ============================================================
# SCAN command
# ============================================================
def cmd_scan(args):
    """Disk usage scan - read-only."""
    print_header("Disk Scan - Usage Overview")

    # Disk overview (show both system and data volumes for clarity)
    print(f"\n  {C.BOLD}Disk Overview (APFS Container):{C.RESET}")
    print(f"    {C.DIM}Note: macOS APFS uses a shared container. '/' is read-only system snapshot.{C.RESET}")
    print(f"    {C.DIM}User data lives on /System/Volumes/Data. Free space is shared.{C.RESET}")
    rc, out, _ = run_cmd(["df", "-h", "/System/Volumes/Data"])
    if rc == 0:
        for line in out.split("\n"):
            print(f"    {line}")
    # Also show container-level info
    vol_info = get_data_volume_info()
    if vol_info["avail"] > 0:
        print(f"\n    {C.BOLD}Container Summary:{C.RESET}")
        print(f"      Total: {human_size(vol_info['total'])}")
        print(f"      Used (Data vol): {human_size(vol_info['used'])} ({vol_info['capacity']})")
        print(f"      Free (shared): {C.GREEN}{human_size(vol_info['avail'])}{C.RESET}")

    # Top 20 largest directories
    print(f"\n  {C.BOLD}Top 20 Largest Directories (~/, depth 3):{C.RESET}")
    rc, out, _ = run_cmd(["du", "-h", "-d", "3", str(HOME)], timeout=120)
    if rc == 0 or out:
        lines = out.split("\n")
        sized = []
        for line in lines:
            parts = line.split("\t", 1)
            if len(parts) == 2:
                size_str = parts[0].strip()
                dpath = parts[1].strip()
                multiplier = 1
                num_str = size_str.rstrip("BKMGTP")
                try:
                    num = float(num_str)
                    if "G" in size_str:
                        multiplier = 1024 * 1024 * 1024
                    elif "M" in size_str:
                        multiplier = 1024 * 1024
                    elif "K" in size_str:
                        multiplier = 1024
                    sized.append((num * multiplier, size_str, dpath))
                except ValueError:
                    pass
        sized.sort(key=lambda x: x[0], reverse=True)
        for _, sz, dpath in sized[:20]:
            print(f"    {sz:>8s}  {dpath}")
    else:
        print(f"    {C.RED}Unable to scan (timeout or permission error){C.RESET}")

    # Top 20 largest files (with sparse file detection)
    print(f"\n  {C.BOLD}Top 20 Largest Files (~/) [disk usage]:{C.RESET}")
    print(f"    {C.DIM}Sparse files show: disk_usage / logical_size{C.RESET}")
    rc, out, _ = run_cmd(
        ["find", str(HOME), "-type", "f", "-size", "+100M"],
        timeout=120
    )
    if rc == 0 or out:
        files_with_size = []
        for fpath in out.split("\n"):
            fpath = fpath.strip()
            if fpath:
                try:
                    p = Path(fpath)
                    logical = p.stat().st_size
                    disk = p.stat().st_blocks * 512
                    files_with_size.append((disk, logical, fpath))
                except OSError:
                    pass
        # Sort by disk usage (actual blocks), not logical size
        files_with_size.sort(key=lambda x: x[0], reverse=True)
        for disk, logical, fpath in files_with_size[:20]:
            if disk < logical * 0.8:  # sparse file
                print(f"    {C.YELLOW}{human_size(disk):>10s}{C.RESET} / {human_size(logical)} (sparse)  {fpath}")
            else:
                print(f"    {human_size(disk):>10s}  {fpath}")
    else:
        print(f"    {C.DIM}No files > 100MB found or scan timed out{C.RESET}")

    # Docker disk usage
    print(f"\n  {C.BOLD}Docker Disk Usage:{C.RESET}")
    rc, out, _ = run_cmd(["docker", "system", "df"], timeout=15)
    if rc == 0:
        for line in out.split("\n"):
            print(f"    {line}")
    else:
        print(f"    {C.DIM}Docker not available (daemon not running){C.RESET}")
    # Docker.raw sparse file info
    docker_raw = HOME / "Library" / "Containers" / "com.docker.docker" / "Data" / "vms" / "0" / "data" / "Docker.raw"
    if docker_raw.exists():
        logical = file_logical_size(docker_raw)
        disk = file_disk_usage(docker_raw)
        print(f"    {C.YELLOW}Docker.raw:{C.RESET}")
        print(f"      Logical size: {human_size(logical)} (APFS sparse, NOT real usage)")
        print(f"      Disk usage:   {C.BOLD}{human_size(disk)}{C.RESET} (actual blocks on disk)")
        if is_sparse_file(docker_raw):
            print(f"      {C.DIM}This is a sparse file. Logical size ≠ disk usage.{C.RESET}")

    # Cache sizes
    print(f"\n  {C.BOLD}Cache Sizes:{C.RESET}")
    caches = {
        "Homebrew cache": HOME / "Library" / "Caches" / "Homebrew",
        "npm cache": HOME / ".npm" / "_cacache",
        "pip cache": HOME / "Library" / "Caches" / "pip",
        "cargo cache": HOME / ".cargo" / "registry",
        "go build cache": HOME / "Library" / "Caches" / "go-build",
        "Downloads": HOME / "Downloads",
        "OpenClaw browser cache": HOME / ".openclaw" / "chromium-data",
        "VSCode cache": HOME / "Library" / "Application Support" / "Code" / "Cache",
        "Chrome cache": HOME / "Library" / "Caches" / "Google" / "Chrome",
    }
    for name, cpath in caches.items():
        if cpath.exists():
            sz = dir_size(cpath)
            print(f"    {human_size(sz):>10s}  {name} ({cpath})")
        else:
            print(f"    {C.DIM}       N/A  {name} (not found){C.RESET}")

    # Model directories (RED - display only)
    print(f"\n  {C.BOLD}{C.RED}Model Directories (READ-ONLY, never clean):{C.RESET}")
    model_dirs = {
        "HuggingFace": HOME / ".cache" / "huggingface",
        "LM Studio": HOME / ".cache" / "lm-studio",
        "Ollama": HOME / ".ollama",
        "~/models": HOME / "models",
    }
    for name, mpath in model_dirs.items():
        if mpath.exists():
            sz = dir_size(mpath)
            print(f"    {C.RED}{human_size(sz):>10s}  {name} ({mpath}){C.RESET}")
        else:
            print(f"    {C.DIM}       N/A  {name} (not found){C.RESET}")
    print()


# ============================================================
# PLAN command helpers
# ============================================================
def get_green_items() -> list:
    """Return list of (description, path, estimated_size) for safe cleanup."""
    items = []

    # Homebrew cache
    p = HOME / "Library" / "Caches" / "Homebrew"
    if p.exists():
        items.append(("Homebrew cache", p, dir_size(p)))

    # npm cache
    p = HOME / ".npm" / "_cacache"
    if p.exists():
        items.append(("npm cache", p, dir_size(p)))

    # pip cache
    p = HOME / "Library" / "Caches" / "pip"
    if p.exists():
        items.append(("pip cache", p, dir_size(p)))

    # cargo cache
    p = HOME / ".cargo" / "registry"
    if p.exists():
        items.append(("cargo registry cache", p, dir_size(p)))

    # go build cache
    p = HOME / "Library" / "Caches" / "go-build"
    if p.exists():
        items.append(("Go build cache", p, dir_size(p)))

    # .DS_Store files
    try:
        ds_total = 0
        for ds in HOME.rglob(".DS_Store"):
            try:
                ds_total += ds.stat().st_size
            except OSError:
                pass
        if ds_total > 0:
            items.append((".DS_Store files", HOME, ds_total))
    except (OSError, PermissionError):
        pass

    # macOS Trash
    trash = HOME / ".Trash"
    if trash.exists():
        sz = dir_size(trash)
        if sz > 0:
            items.append(("macOS Trash", trash, sz))

    # Old DMG/ZIP in Downloads (>30 days)
    dl = HOME / "Downloads"
    if dl.exists():
        now = time.time()
        old_sz = 0
        for f in dl.iterdir():
            try:
                if f.is_file() and f.suffix.lower() in (".dmg", ".zip", ".pkg"):
                    if (now - f.stat().st_mtime) > 30 * 86400:
                        old_sz += f.stat().st_size
            except OSError:
                pass
        if old_sz > 0:
            items.append(("Old installers in Downloads (>30d)", dl, old_sz))

    # Browser caches
    browser_caches = [
        ("Chrome cache", HOME / "Library" / "Caches" / "Google" / "Chrome"),
        ("VSCode cache", HOME / "Library" / "Application Support" / "Code" / "Cache"),
    ]
    for name, bp in browser_caches:
        if bp.exists():
            sz = dir_size(bp)
            if sz > 0:
                items.append((name, bp, sz))

    return items


def get_yellow_items() -> list:
    """Return list of (description, path, estimated_size) for confirm-required."""
    items = []

    # Docker dangling images
    rc, out, _ = run_cmd(
        ["docker", "images", "-f", "dangling=true", "--format", "{{.Size}}"],
        timeout=10
    )
    if rc == 0 and out.strip():
        count = len(out.strip().split("\n"))
        items.append((f"Docker dangling images ({count})", Path("/var/lib/docker"), 0))

    # Old large log files
    log_dirs = [HOME / "Library" / "Logs"]
    for ld in log_dirs:
        if ld.exists():
            try:
                for f in ld.rglob("*"):
                    if f.is_file() and f.stat().st_size > 100 * 1024 * 1024:
                        items.append((f"Large log: {f.name}", f, f.stat().st_size))
            except (OSError, PermissionError):
                pass

    # Downloads older than 60 days (non-installer)
    dl = HOME / "Downloads"
    if dl.exists():
        now = time.time()
        old_sz = 0
        for f in dl.iterdir():
            try:
                if f.is_file() and f.suffix.lower() not in (".dmg", ".zip", ".pkg"):
                    if (now - f.stat().st_mtime) > 60 * 86400:
                        old_sz += f.stat().st_size
            except OSError:
                pass
        if old_sz > 0:
            items.append(("Old Downloads files (>60d, non-installer)", dl, old_sz))

    return items


def get_red_items() -> list:
    """Return list of (description, path, size) for NEVER-CLEAN display."""
    items = []
    red_dirs = {
        "OpenClaw workspace": HOME / ".openclaw",
        "Claude config": HOME / ".claude",
        "SSH keys": HOME / ".ssh",
        "Shell config (.zshrc)": HOME / ".zshrc",
        "HuggingFace models": HOME / ".cache" / "huggingface",
        "LM Studio models": HOME / ".cache" / "lm-studio",
        "Ollama models": HOME / ".ollama",
        "User models": HOME / "models",
        "Tidalab (Clash)": HOME / "Library" / "Application Support" / "tidalab",
    }
    for name, rpath in red_dirs.items():
        if rpath.exists():
            if rpath.is_file():
                sz = rpath.stat().st_size
            else:
                sz = dir_size(rpath)
            items.append((name, rpath, sz))

    # Docker.raw - display with actual disk usage, NOT logical size
    docker_raw = HOME / "Library" / "Containers" / "com.docker.docker" / "Data" / "vms" / "0" / "data" / "Docker.raw"
    if docker_raw.exists():
        logical = file_logical_size(docker_raw)
        disk = file_disk_usage(docker_raw)
        # Use disk usage as the "size" to avoid misleading totals
        items.append(
            (f"Docker.raw (disk: {human_size(disk)}, logical: {human_size(logical)} - SPARSE)",
             docker_raw, disk)
        )

    return items


# ============================================================
# PLAN command
# ============================================================
def cmd_plan(args):
    """Generate cleanup plan with risk classification."""
    print_header("Cleanup Plan - Risk Classification")

    # Green
    print(f"\n  {C.GREEN}{C.BOLD}[GREEN] Safe to Clean:{C.RESET}")
    green_items = get_green_items()
    green_total = 0
    if green_items:
        for desc, path, sz in green_items:
            print(f"    {C.GREEN}\u25cf{C.RESET} {desc}: {human_size(sz)}")
            green_total += sz
        print(f"    {C.GREEN}{C.BOLD}Total Green: {human_size(green_total)}{C.RESET}")
    else:
        print(f"    {C.DIM}Nothing found{C.RESET}")

    # Yellow
    print(f"\n  {C.YELLOW}{C.BOLD}[YELLOW] Needs Confirmation:{C.RESET}")
    yellow_items = get_yellow_items()
    yellow_total = 0
    if yellow_items:
        for desc, path, sz in yellow_items:
            size_display = human_size(sz) if sz > 0 else "size varies"
            print(f"    {C.YELLOW}\u25cf{C.RESET} {desc}: {size_display}")
            yellow_total += sz
        print(f"    {C.YELLOW}{C.BOLD}Total Yellow: ~{human_size(yellow_total)}{C.RESET}")
    else:
        print(f"    {C.DIM}Nothing found{C.RESET}")

    # Red
    print(f"\n  {C.RED}{C.BOLD}[RED] NEVER Clean (display only):{C.RESET}")
    red_items = get_red_items()
    red_total = 0
    if red_items:
        for desc, path, sz in red_items:
            print(f"    {C.RED}\u25cf{C.RESET} {desc}: {human_size(sz)} @ {path}")
            red_total += sz
        print(f"    {C.RED}{C.BOLD}Total Red (protected): {human_size(red_total)}{C.RESET}")
    else:
        print(f"    {C.DIM}Nothing found{C.RESET}")

    print(f"\n  {C.BOLD}Summary:{C.RESET}")
    print(f"    Estimated safe savings (Green): {C.GREEN}{human_size(green_total)}{C.RESET}")
    print(f"    Potential savings with confirm (Yellow): {C.YELLOW}~{human_size(yellow_total)}{C.RESET}")
    print(f"    Protected data (Red): {C.RED}{human_size(red_total)}{C.RESET}")
    print()


# ============================================================
# EXPLAIN command
# ============================================================
def cmd_explain(args):
    """Natural language explanation of disk usage and cleanup advice."""
    print_header("Explain - Disk Usage Analysis")
    vol_info = get_data_volume_info()
    avail_gb = vol_info["avail"] / (1024**3) if vol_info["avail"] > 0 else 0
    used_gb = vol_info["used"] / (1024**3) if vol_info["used"] > 0 else 0

    print(f"\n  {C.BOLD}Current State:{C.RESET}")
    print(f"    Disk: {used_gb:.1f} GB used, {avail_gb:.1f} GB free ({vol_info['capacity']})")
    if avail_gb < 20:
        print(f"    {C.RED}\u26a0 LOW SPACE WARNING: less than 20 GB free{C.RESET}")
    elif avail_gb < 50:
        print(f"    {C.YELLOW}\u26a0 Moderate pressure: consider cleanup{C.RESET}")
    else:
        print(f"    {C.GREEN}\u2713 Healthy: sufficient free space{C.RESET}")

    print(f"\n  {C.BOLD}Major Disk Consumers:{C.RESET}")

    explanations = [
        ("~/.omlx (MLX local inference)", "~61 GB",
         "Local ML models + inference KV cache. Models (14GB) are needed for oMLX service. "
         "Cache (55GB) speeds up repeated inference but CAN be rebuilt if deleted. "
         "Caution: clearing cache degrades performance until rebuilt.",
         "Yellow"),
        ("~/projects/sf6-fightstyle-lab", "~16 GB",
         "Active project. Output videos, source recordings, git history. "
         "Do NOT delete source data. Old _trash_staging was cleared (22GB freed on 2026-06-09).",
         "Red (active project)"),
        ("~/Library/Caches", "~3.3 GB",
         "System/app caches: pip, Homebrew, VSCode updates, Playwright browsers. "
         "Safe to clear selectively. Will be re-downloaded when needed.",
         "Green"),
        ("~/Downloads", "~3.6 GB",
         "Old DMGs (Chrome, VSCode, Termius, Godot), training videos. "
         "DMGs older than 30 days are safe to delete.",
         "Green/Yellow"),
        ("~/.npm/_cacache", "was 2.2 GB (cleared 2026-06-09)",
         "npm package cache. Rebuilds on next install. Always safe to clear.",
         "Green"),
        ("Docker.raw", "2 GB actual (228 GB logical - SPARSE!)",
         "APFS sparse file. DO NOT judge by ls -l size. Actual disk usage is ~2GB. "
         "If Docker is not needed, entire com.docker.docker container could be removed, "
         "but this requires deliberate decision.",
         "Red"),
        ("~/.openclaw", "~2.2 GB",
         "OpenClaw runtime: agents, browser profile, workspace, sessions. "
         "NEVER delete. Contains agent state, skills, and configuration.",
         "Red"),
        ("~/.claude", "~358 MB",
         "Claude CLI config and session logs. NEVER delete.",
         "Red"),
    ]

    for name, size, explanation, risk in explanations:
        color = C.GREEN if "Green" in risk else (C.YELLOW if "Yellow" in risk else C.RED)
        print(f"\n    {C.BOLD}{name}{C.RESET} ({size})")
        print(f"      {explanation}")
        print(f"      Risk: {color}{risk}{C.RESET}")

    print(f"\n  {C.BOLD}Key Lessons (from 2026-06 incidents):{C.RESET}")
    print(f"    1. Docker.raw logical size \u2260 disk usage (sparse file)")
    print(f"    2. df -h / reports system snapshot, NOT user data volume")
    print(f"    3. oMLX cache grows ~2GB/day with active inference")
    print(f"    4. Never kill openclaw/claude/clash/mihomo/sing-box")
    print(f"    5. Always use /System/Volumes/Data for real disk stats")
    print()


# ============================================================
# GROWTH command
# ============================================================
def cmd_growth(args):
    """Show recent disk growth (last 30 days) - fast mode."""
    print_header("Growth - Recent 30-Day Disk Changes")
    print(f"\n  {C.DIM}Scanning files modified in last 30 days (>10MB only for speed)...{C.RESET}\n")

    # Find large files modified in last 30 days, group by top-level dir
    rc, out, _ = run_cmd(
        ["find", str(HOME), "-maxdepth", "4", "-type", "f",
         "-mtime", "-30", "-size", "+10M", "-exec", "stat", "-f", "%z %N", "{}" , ";"],
        timeout=90
    )

    if rc != 0 and not out:
        print(f"  {C.RED}Scan failed or timed out{C.RESET}")
        return

    # Group by top 2 directory levels under HOME
    dir_totals = {}
    file_list = []
    home_str = str(HOME)
    for line in out.split("\n"):
        line = line.strip()
        if not line:
            continue
        parts = line.split(" ", 1)
        if len(parts) != 2:
            continue
        try:
            size = int(parts[0])
            fpath = parts[1]
        except ValueError:
            continue

        # Get relative path and group
        if fpath.startswith(home_str):
            rel = fpath[len(home_str)+1:]
            segments = rel.split("/")
            if len(segments) >= 2:
                group = segments[0] + "/" + segments[1]
            else:
                group = segments[0]
        else:
            group = fpath

        dir_totals[group] = dir_totals.get(group, 0) + size
        file_list.append((size, fpath))

    # Print top directories by growth
    print(f"  {C.BOLD}Top 20 Directories by Recent Growth (30d, files >10MB):{C.RESET}")
    sorted_dirs = sorted(dir_totals.items(), key=lambda x: x[1], reverse=True)
    for dirname, total in sorted_dirs[:20]:
        print(f"    {human_size(total):>10s}  ~/{dirname}")

    # Print top files
    print(f"\n  {C.BOLD}Top 15 Recently Modified Large Files:{C.RESET}")
    file_list.sort(key=lambda x: x[0], reverse=True)
    for size, fpath in file_list[:15]:
        # Shorten path for display
        if fpath.startswith(home_str):
            display = "~/" + fpath[len(home_str)+1:]
        else:
            display = fpath
        if len(display) > 80:
            display = display[:40] + "..." + display[-37:]
        print(f"    {human_size(size):>10s}  {display}")

    total_growth = sum(dir_totals.values())
    print(f"\n  {C.BOLD}Total recent growth (files >10MB, 30d): {human_size(total_growth)}{C.RESET}")
    print(f"  {C.DIM}Note: This undercounts small files for speed. Actual growth may be higher.{C.RESET}")
    print()


# ============================================================
# CLEAN command
# ============================================================
def cmd_clean(args):
    """Clean command - dry-run only in this version."""
    if args.apply:
        print(f"\n  {C.RED}{C.BOLD}\u26d4 \u5f53\u524d\u7248\u672c\u7981\u6b62\u6267\u884c\u771f\u5b9e\u5220\u9664\uff0c\u8bf7\u5148\u4f7f\u7528 --dry-run \u5e76\u4eba\u5de5\u786e\u8ba4\u3002{C.RESET}")
        print(f"  {C.DIM}This version does not perform any actual deletions.{C.RESET}")
        print(f"  {C.DIM}Use: python3 mac_cleanup.py clean --dry-run{C.RESET}\n")
        return

    if not args.dry_run:
        print(f"\n  {C.YELLOW}Please specify --dry-run or --apply{C.RESET}")
        print(f"  Usage: python3 mac_cleanup.py clean --dry-run")
        return

    # Dry-run mode
    print_header("Clean (DRY-RUN) - No files will be deleted")
    print(f"\n  {C.BOLD}Simulating cleanup of GREEN items...{C.RESET}\n")

    green_items = get_green_items()
    total_freed = 0

    if not green_items:
        print(f"  {C.DIM}No cleanable items found.{C.RESET}")
        return

    for desc, path, sz in green_items:
        # Double-check protection
        if is_protected(path):
            print(f"  {C.RED}SKIP (protected):{C.RESET} {desc} @ {path}")
            continue
        print(f"  {C.GREEN}[DRY-RUN] Would clean:{C.RESET} {desc}")
        print(f"           Path: {path}")
        print(f"           Size: {human_size(sz)}")
        print()
        total_freed += sz

    sep = "\u2500" * 50
    print(f"  {C.BOLD}{sep}{C.RESET}")
    print(f"  {C.GREEN}{C.BOLD}Estimated space to free: {human_size(total_freed)}{C.RESET}")
    print(f"  {C.DIM}No files were deleted. This was a dry-run.{C.RESET}")
    print(f"\n  {C.YELLOW}To proceed with actual cleanup (future version):{C.RESET}")
    print(f"  {C.DIM}  python3 mac_cleanup.py clean --apply{C.RESET}")
    print(f"  {C.DIM}  (Currently blocked for safety){C.RESET}\n")


# ============================================================
# Main CLI
# ============================================================
def main():
    parser = argparse.ArgumentParser(
        description="Mac Mini Safe Cleanup Tool - Diagnostic & Planning",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Commands:
  doctor      System health check (read-only)
  scan        Disk usage scan (read-only)
  plan        Generate cleanup plan (Green/Yellow/Red)
  explain     Natural language explanation of disk usage
  growth      Recent 30-day disk growth analysis
  clean       Cleanup simulation (--dry-run only)

Safety: This tool NEVER deletes protected paths or kills critical processes.
        """
    )
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # doctor
    subparsers.add_parser("doctor", help="System health check")

    # scan
    subparsers.add_parser("scan", help="Disk usage scan")

    # plan
    subparsers.add_parser("plan", help="Generate cleanup plan")

    # explain
    subparsers.add_parser("explain", help="Natural language disk explanation")

    # growth
    subparsers.add_parser("growth", help="Recent 30-day growth analysis")

    # clean
    clean_parser = subparsers.add_parser("clean", help="Run cleanup (dry-run only)")
    clean_group = clean_parser.add_mutually_exclusive_group()
    clean_group.add_argument(
        "--dry-run", action="store_true", help="Simulate cleanup without deleting"
    )
    clean_group.add_argument(
        "--apply", action="store_true", help="(BLOCKED) Apply cleanup"
    )

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    commands = {
        "doctor": cmd_doctor,
        "scan": cmd_scan,
        "plan": cmd_plan,
        "explain": cmd_explain,
        "growth": cmd_growth,
        "clean": cmd_clean,
    }

    cmd_func = commands.get(args.command)
    if cmd_func:
        cmd_func(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
