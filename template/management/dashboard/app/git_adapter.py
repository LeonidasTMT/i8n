"""Git integration adapter (spec §5).

The harness is aware of the repository but is NOT a version-control system.
Git remains authoritative for history, diffs, attribution and rollback.

Rules:
- All operations run against one configured repository root (REPO_ROOT).
- Only fixed git subcommands are used; no shell, no arbitrary arguments.
- Path arguments must resolve inside REPO_ROOT.
- The adapter never commits, resets, checks out, or discards anything.

Operations (spec §5.8):
    get_repository_status()
    get_current_commit()
    get_current_branch()
    get_file_history(path, limit)
    get_file_diff(ref_a, ref_b, path)
    verify_commit(sha)
    find_submission_commit(submission_id)
"""

import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent  # workspace root (ikusei_i18n)

# commit-message convention: a line "Submission: <SUBMISSION_ID>" associates
# a commit with one or more harness submissions (spec §5.7).
SUBMISSION_TOKEN_RE = re.compile(r"submission:\s*([A-Za-z0-9._-]+)", re.IGNORECASE)


class GitError(Exception):
    pass


def _git(*args, timeout=60):
    """Run one fixed git command inside REPO_ROOT. No shell."""
    cmd = ["git", "-C", str(REPO_ROOT), *args]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError:
        raise GitError("git executable not found")
    except subprocess.TimeoutExpired:
        raise GitError(f"git timed out after {timeout}s: git {' '.join(args)}")
    if proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed: {proc.stderr.strip()[:300]}")
    return proc.stdout


def _require_inside_repo(path):
    p = Path(path)
    if not p.is_absolute():
        p = REPO_ROOT / p
    try:
        common = os.path.commonpath([str(REPO_ROOT.resolve()), str(p.resolve())])
    except ValueError:
        raise GitError(f"path outside repository: {path}")
    if common != str(REPO_ROOT.resolve()):
        raise GitError(f"path outside repository: {path}")
    return p


def _rel(path):
    """Repo-relative posix path for git arguments."""
    return Path(_require_inside_repo(path)).relative_to(REPO_ROOT).as_posix()


def _sha_ok(ref):
    return bool(re.fullmatch(r"[0-9a-f]{7,40}", ref or ""))


def _ref_exists(ref):
    try:
        _git("rev-parse", "--verify", "--quiet", ref + "^{commit}")
        return True
    except GitError:
        return False


def _parse_log(fmt_out, sep="\x1f"):
    rows = []
    for line in fmt_out.splitlines():
        if not line:
            continue
        parts = line.split(sep)
        if len(parts) < 5:
            continue
        sha, author, date_iso, subject, body = (parts + [""] * 5)[:5]
        rows.append({
            "sha": sha, "author": author, "date": date_iso,
            "subject": subject.strip(), "message": subject.strip() + ("\n" + body if body else ""),
        })
    return rows


def _log_args(fmt):
    # %x1f = unit separator between fields; keep bodies on one line via %B? no:
    # use subject + full body separately.
    return ["log", "--all", f"--format={fmt}%x1f%B"]


def get_repository_status():
    """Branch, HEAD, working-tree status (spec §5.2/§5.5)."""
    head_sha = _git("rev-parse", "HEAD").strip() or None
    branch = _git("branch", "--show-current").strip() or None
    porcelain = _git("status", "--porcelain")
    staged, unstaged, untracked = [], [], []
    for line in porcelain.splitlines():
        if not line:
            continue
        xy, path = line[:2], line[3:].strip()
        if xy.startswith("??"):
            untracked.append(path)
        else:
            if xy[0] not in (" ",):
                staged.append(path)
            if xy[1] not in (" ", "?"):
                unstaged.append(path)
    ahead = behind = None
    try:
        summary = _git("rev-list", "--left-right", "--count", "@{u}...HEAD").strip()
        if summary:
            left, right = summary.split()
            behind, ahead = int(left), int(right)
    except GitError:
        pass  # no upstream configured
    return {
        "repo_root": str(REPO_ROOT),
        "branch": branch,
        "head_sha": head_sha,
        "clean": not (staged or unstaged or untracked),
        "staged_files": staged[:200],
        "unstaged_files": unstaged[:200],
        "untracked_files": untracked[:200],
        "ahead": ahead,
        "behind": behind,
    }


def get_current_commit():
    out = _git("log", "-1", "--format=%H%x1f%an%x1f%aI%x1f%s")
    sha, author, date_iso, subject = out.split("\x1f", 3)
    return {"sha": sha.strip(), "author": author.strip(),
            "date": date_iso.strip(), "subject": subject.strip()}


def get_current_branch():
    return _git("branch", "--show-current").strip() or None


def get_file_history(path, limit=20):
    rel = _rel(path)
    fmt = "%H%x1f%an%x1f%aI%x1f%s"
    out = _git("log", f"-{int(limit)}", "--format=" + fmt, "--", rel)
    rows = []
    for line in out.splitlines():
        if not line:
            continue
        sha, author, date_iso, subject = line.split("\x1f", 3)
        rows.append({"sha": sha.strip(), "author": author.strip(),
                     "date": date_iso.strip(), "subject": subject.strip()})
    return {"path": rel, "commits": rows}


def get_file_diff(ref_a=None, ref_b=None, path=None):
    """Unified diff.

    - no refs: working-tree vs index for `path` (or whole repo if path None).
    - one ref: that ref vs working tree.
    - two refs: ref_a..ref_b.
    """
    args = ["diff", "--unified=3"]
    if ref_a and ref_b:
        for r in (ref_a, ref_b):
            if not _ref_exists(r):
                raise GitError(f"unknown ref: {r}")
        args += [ref_a, ref_b]
    elif ref_a:
        if not _ref_exists(ref_a):
            raise GitError(f"unknown ref: {ref_a}")
        args += [ref_a]
    if path is not None:
        args += ["--", _rel(path)]
    out = _git(*args, timeout=120)
    return {"diff": out}


def verify_commit(sha):
    if not re.fullmatch(r"[0-9a-f]{4,40}", sha or ""):
        return {"exists": False, "reason": "not a valid sha"}
    if not _ref_exists(sha):
        return {"exists": False, "reason": "unknown object"}
    out = _git("log", "-1", f"--format=%H%x1f%an%x1f%aI%x1f%s", sha)
    full, author, date_iso, subject = out.split("\x1f", 3)
    return {"exists": True, "sha": full.strip(), "author": author.strip(),
            "date": date_iso.strip(), "subject": subject.strip()}


def find_submission_commit(submission_id, limit=20):
    """Find commits whose message carries 'Submission: <id>' (spec §5.7).

    A commit may carry several submission ids; a submission may be part of a
    larger commit. Returns every matching commit (bounded).
    """
    sid = str(submission_id or "").strip()
    if not sid:
        return {"submission_id": None, "commits": [], "error": "submission id required"}
    out = _git("log", "--all", f"-F", "-i", f"--grep=Submission: {sid}",
               f"--format=%H%x1f%an%x1f%aI%x1f%s")
    commits = []
    for line in out.splitlines():
        if not line or "\x1f" not in line:
            continue
        sha, author, date_iso, subject = line.split("\x1f", 3)
        # confirm exact token match (grep -F matches substrings)
        msg = _git("log", "-1", "--format=%B", sha).strip()
        if any(m.group(1) == sid for m in SUBMISSION_TOKEN_RE.finditer(msg)):
            commits.append({"sha": sha.strip(), "author": author.strip(),
                            "date": date_iso.strip(), "subject": subject.strip()})
        if len(commits) >= limit:
            break
    return {"submission_id": sid, "commits": commits}


def submissions_in_commit(sha):
    """All submission ids referenced by one commit message (spec §5.7)."""
    msg = _git("log", "-1", "--format=%B", sha)
    return [m.group(1) for m in SUBMISSION_TOKEN_RE.finditer(msg)]


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
