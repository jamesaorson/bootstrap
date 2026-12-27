#!/usr/bin/python3
"""Delete idle Rust build output in git worktrees and report merged worktrees.

Only cargo profile folders (target/debug, target/<triple>/release, ...) are ever
deleted. Worktrees themselves are only reported.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

HOME = Path.home()
CARGO_TAG = "Signature: 8a477f597d28d172789f06886806bc55\n# This file is a cache directory tag created by cargo."
# Repositories are asked for their worktrees, so those are found wherever they are.
REPO_GLOBS = ("github.com/*/*/.git", "gitlab.com/*/*/.git", "git.sr.ht/*/*/.git")
# Agents also keep full clones here, which no repository knows about.
AGENT_GLOBS = (".t3/worktrees/*/*/.git", ".grok/worktrees/*/*/.git", ".claude/worktrees/*/.git")
SKIP_DIRS = {".git", "node_modules"}
LABEL = "com.jamesaorson.worktree-cleanup"
NOTIFIED = HOME / "Library/Caches" / LABEL / "notified"


def run(*command):
    return subprocess.run(command, capture_output=True, text=True, timeout=120)


def linked_worktrees(repo):
    lines = run("git", "-C", str(repo), "worktree", "list", "--porcelain").stdout.splitlines()
    paths = [Path(line[len("worktree "):]) for line in lines if line.startswith("worktree ")]
    return paths[1:]  # git always lists the main checkout first


def worktrees(home=HOME):
    repos = [git.parent for glob in REPO_GLOBS for git in home.glob(glob) if git.is_dir()]
    found = {git.parent for glob in AGENT_GLOBS for git in home.glob(glob)}
    found.update(path for repo in repos for path in linked_worktrees(repo))
    return sorted({path.resolve() for path in found if (path / ".git").exists()})


def open_paths():
    # lsof exits 1 for harmless warnings, so judge it by its output.
    lines = run("/usr/sbin/lsof", "-w", "-u", str(os.getuid()), "-Fn").stdout.splitlines()
    paths = {line[1:] for line in lines if line.startswith("n/")}
    if not paths:
        sys.exit("lsof listed no open files, so nothing is safe to delete. Try: worktree-cleanup doctor")
    return paths


def in_use(worktree, paths):
    prefix = f"{worktree}/"
    return any(path == str(worktree) or path.startswith(prefix) for path in paths)


def is_cargo_target(path):
    try:
        return not path.is_symlink() and (path / "CACHEDIR.TAG").read_text().startswith(CARGO_TAG)
    except OSError:
        return False


def cargo_targets(worktree):
    for root, dirs, _ in os.walk(worktree):
        dirs[:] = [name for name in dirs if name not in SKIP_DIRS]
        if "target" in dirs and is_cargo_target(Path(root, "target")):
            dirs.remove("target")
            yield Path(root, "target")


def newest_change_and_size(path):
    newest, size = path.lstat().st_mtime, 0
    for root, dirs, files in os.walk(path):
        for name in dirs + files:
            info = os.lstat(os.path.join(root, name))
            newest, size = max(newest, info.st_mtime), size + info.st_blocks * 512
    return newest, size


def profile_dirs(target):
    candidates = [*target.glob("*/.fingerprint"), *target.glob("*/*/.fingerprint")]
    return [path.parent for path in candidates if not path.parent.is_symlink()]


def clean_worktree(worktree, idle_hours, paths, dry_run):
    """Return [(folder, bytes)] for the build output that was (or would be) deleted."""
    if in_use(worktree, paths):
        return []
    removed = []
    for target in cargo_targets(worktree):
        try:
            newest, _ = newest_change_and_size(target)
            if time.time() - newest < idle_hours * 3600:
                continue
            for folder in profile_dirs(target):
                size = newest_change_and_size(folder)[1]
                if not dry_run:
                    shutil.rmtree(folder)
                removed.append((folder, size))
        except OSError as error:  # files changing under us means it is not idle
            print(f"  skipped {target}: {error}")
    return removed


def repo_name(url):
    match = re.search(r"github\.com[:/](.+?/.+?)(?:\.git)?/?$", url)
    return match.group(1) if match else None


def is_merged(pulls, head):
    return any(pull["merged_at"] and pull["head"]["sha"] == head for pull in pulls)


def merged_state(worktree):
    """Return 'merged', 'no', or 'unknown' when git or GitHub cannot answer."""
    status = run("git", "-C", str(worktree), "--no-optional-locks", "status", "--porcelain")
    head = run("git", "-C", str(worktree), "rev-parse", "HEAD")
    remote = run("git", "-C", str(worktree), "remote", "get-url", "origin")
    if status.returncode or head.returncode:
        return "unknown"
    repo = repo_name(remote.stdout.strip())
    if status.stdout or not repo:
        return "no"
    sha = head.stdout.strip()
    reply = run("gh", "api", f"repos/{repo}/commits/{sha}/pulls")
    if reply.returncode:
        # GitHub answers 422 for a commit that was never pushed.
        return "no" if "422" in reply.stderr else "unknown"
    return "merged" if is_merged(json.loads(reply.stdout), sha) else "no"


def first_today(stamp):
    """Return True once per calendar day, remembering it in the stamp's modification time."""
    today = datetime.now().date()
    if stamp.exists() and datetime.fromtimestamp(stamp.stat().st_mtime).date() == today:
        return False
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.touch()
    return True


def notify(message):
    script = f'display notification {json.dumps(message)} with title "Worktree cleanup"'
    run("/usr/bin/osascript", "-e", script)


def command_run(args):
    print(f"== {datetime.now():%Y-%m-%d %H:%M}{' (dry run)' if args.dry_run else ''}")
    paths, found = open_paths(), worktrees()
    removed = [item for tree in found for item in clean_worktree(tree, args.idle_hours, paths, args.dry_run)]
    for folder, size in removed:
        print(f"  {'would delete' if args.dry_run else 'deleted'} {size / 1e9:.1f} GB  {folder}")
    idle = [tree for tree in found if not in_use(tree, paths)]
    with ThreadPoolExecutor(8) as pool:
        states = dict(zip(idle, pool.map(merged_state, idle)))
    ready = [tree for tree, state in states.items() if state == "merged"]
    unknown = [tree for tree, state in states.items() if state == "unknown"]
    for tree in ready:
        print(f"  merged and clean, ready to remove: {tree}")
    for tree in unknown:
        print(f"  could not check: {tree}")
    total = sum(size for _, size in removed) / 1e9
    summary = f"{total:.1f} GB of idle Rust output, {len(ready)} merged worktrees ready to remove"
    print(f"  {len(found)} worktrees: {summary}, {len(unknown)} not checked")
    if not args.dry_run and (removed or ready) and first_today(NOTIFIED):
        notify(summary)
    return 0


def command_doctor(_):
    checks = (
        ("git works", ("git", "--version"), "install it: xcode-select --install"),
        ("GitHub answers", ("gh", "api", "rate_limit"), "run: gh auth login"),
        ("scheduled job is loaded", ("launchctl", "print", f"gui/{os.getuid()}/{LABEL}"),
         f"run: {Path(__file__).resolve().parent}/setup"),
    )
    failed = 0
    for name, command, fix in checks:
        try:
            good = run(*command).returncode == 0
        except OSError:
            good = False
        failed += not good
        print(f"ok    {name}" if good else f"FAIL  {name}: {fix}")
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(prog="worktree-cleanup", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    clean = commands.add_parser("run", help="delete idle build output and report merged worktrees")
    clean.add_argument("--dry-run", action="store_true", help="show what would be deleted")
    clean.add_argument("--idle-hours", type=float, default=12, help="leave newer output alone (default: 12)")
    clean.set_defaults(handler=command_run)
    commands.add_parser("doctor", help="check that everything it needs works").set_defaults(handler=command_doctor)
    args = parser.parse_args()
    sys.exit(args.handler(args))


if __name__ == "__main__":
    main()
