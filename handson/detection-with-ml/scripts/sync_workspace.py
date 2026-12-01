"""Upload the hands-on folders to a shared Workspace (a Workspace object inside a database) and publish them (COMMIT).

Use it to place files with SQL (ADD LIVE VERSION -> PUT -> COMMIT) instead of uploading from the Snowsight UI.
The role that runs it needs ownership of the schema that holds the Workspace (or USAGE plus CREATE WORKSPACE).
Uploaded (see TARGETS): the notebooks (notebooks/ja/ and notebooks/en/, including their README.md guides), the code and SQL
folders, and the learner-facing documents: README.md, README.en.md and the whole docs/ tree (docs/README.md, docs/ja/, docs/en/).
scripts/setup_environment.py calls sync() for the whole environment setup; this script is the stand-alone way to re-sync only the files.

Only files known to git are uploaded (git ls-files --cached --others --exclude-standard under the repository root: tracked files plus new,
not-yet-committed files, but never git-ignored ones); without git, every file under the targets is uploaded.
Run it as DETECTION_ML_ROLE (SNOWFLAKE_ROLE=DETECTION_ML_ROLE): the role that creates the Workspace owns it, and participants
need GRANT READ / WRITE ON WORKSPACE ... on it (a warning is printed when the current role is a different one).

Usage: uv run python scripts/sync_workspace.py [--workspace DETECTION_ML_STUDY.PUBLIC.DETECTION_ML_JA] [--prune] [--dry-run]
  --prune    after uploading, remove files under the synced targets that no longer exist locally (for example notebooks left from an older layout)
  --dry-run  only print what would be uploaded / removed (no PUT, REMOVE, or COMMIT; with --prune it still runs a read-only LIST)
The connection is given by the environment variables SNOWFLAKE_CONNECTION_NAME / SNOWFLAKE_PRIVATE_KEY_FILE / SNOWFLAKE_ROLE (see common/session.py).
Note: in a shared Workspace, uploaded content is not visible to other users until you COMMIT.
"""

import argparse
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common.session import get_session  # noqa: E402

TARGETS = [
    "README.md", "README.en.md",  # learner-facing entry points
    "docs",  # includes docs/README.md, docs/ja/ and docs/en/
    "notebooks",  # includes notebooks/ja/ and notebooks/en/ (the notebooks and the README.md guides)
    "common", "jobs", "data", "setup", "pipelines", "monitoring", "review_app", "requirements.txt",
]
SKIP_DIRS = {"__pycache__", ".ipynb_checkpoints"}
SKIP_NAMES = {".DS_Store"}
# Never removed by prune, even when they are not in the repository: files Snowsight and the notebook kernel create in a Workspace
PRUNE_KEEP_DIRS = {"__pycache__", ".ipynb_checkpoints", ".snowflake"}
PRUNE_KEEP_SUFFIXES = {".pyc"}
PARTICIPANT_ROLE = "DETECTION_ML_ROLE"


def git_files(root: pathlib.Path = ROOT) -> set[str] | None:
    """Paths (relative to root, POSIX) of the files git knows under root (tracked, or new and not ignored); None when git is not usable."""
    try:
        res = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    return {p for p in res.stdout.split("\0") if p}


def iter_files():
    tracked = git_files()  # None -> fall back to walking the targets
    for t in TARGETS:
        p = ROOT / t
        if p.is_file():
            if tracked is None or t in tracked:
                yield p
            continue
        for f in sorted(p.rglob("*")):
            rel = f.relative_to(ROOT)
            if not f.is_file() or (SKIP_DIRS & set(rel.parts)) or f.name in SKIP_NAMES or f.suffix == ".pyc":
                continue
            if tracked is None or rel.as_posix() in tracked:
                yield f


def role_warning(current_role: str | None, ws: str) -> str | None:
    """Warning text when the session role is not the participant role (None when it is)."""
    if (current_role or "").upper() == PARTICIPANT_ROLE:
        return None
    return (
        f"warning: the current role is {current_role}; the Workspace {ws} will be owned by {current_role}. "
        f"Participants need GRANT READ/WRITE ON WORKSPACE {ws} TO ROLE ..., or run with SNOWFLAKE_ROLE={PARTICIPANT_ROLE}."
    )


def is_live_version_exists_error(message: str) -> bool:
    """True when an ADD LIVE VERSION error means that a live version already exists (the only error that may be ignored)."""
    return "already" in message.lower()


def remote_relative_path(listed_name: str, version: str = "live") -> str | None:
    """Turn a LIST result name into a path relative to the version root (None if it is not under it).

    LIST on versions/live/ returns "/versions/live/<path>"; LIST on versions/head/ returns the resolved version name,
    e.g. "/versions/version$3/<path>", so for "head" any version segment is accepted.
    """
    m = re.search(r"(?:^|/)versions/([^/]+)/(.*)$", listed_name, flags=re.IGNORECASE)
    if not m or (version != "head" and m.group(1).lower() != version.lower()):
        return None
    return m.group(2).strip("/") or None


def files_to_prune(remote_paths, local_paths, targets=TARGETS) -> list[str]:
    """Pure function: remote files under one of the targets that are not in the local file set (sorted).

    Files that Snowsight or a notebook kernel creates (__pycache__/, *.pyc, .ipynb_checkpoints/, .snowflake/) are never selected.
    """
    local = set(local_paths)
    out = set()
    for r in remote_paths:
        parts = r.split("/")
        if PRUNE_KEEP_DIRS & set(parts[:-1]) or pathlib.PurePosixPath(r).suffix in PRUNE_KEEP_SUFFIXES:
            continue
        under_target = any(r == t or r.startswith(t + "/") for t in targets)
        if under_target and r not in local:
            out.add(r)
    return sorted(out)


def has_live_version(session, ws: str) -> bool:
    """True when the Workspace already has a live version, i.e. someone has unpublished changes (uploads or drafts)."""
    try:
        session.sql(f"LIST 'snow://workspace/{ws}/versions/live/'").collect()
    except Exception as e:  # noqa: BLE001
        if "live is not found" in str(e).lower():
            return False
        if "does not exist" in str(e).lower():  # the Workspace itself does not exist yet
            return False
        # Fail closed: an unrecognised message (the wording may change) must not be read as "no live version"
        raise RuntimeError(
            f"Could not tell whether {ws} has unpublished changes (a live version): {e}. "
            "Check the Workspace in Snowsight; re-run with --force only if you are sure nobody has unpublished changes."
        ) from e
    return True


class UnpublishedChangesError(RuntimeError):
    """The Workspace has a live version (unpublished changes by someone); syncing would publish or remove them."""


def sync(session, ws: str, prune: bool = False, dry_run: bool = False, force: bool = False) -> dict[str, int]:
    """Upload the TARGETS to the Workspace `ws` (creating it if needed) and COMMIT. Returns {"uploaded", "removed", "head"} counts.

    dry_run: print the plan only (no CREATE / PUT / REMOVE / COMMIT). `session` may be None unless prune is also set
    (the prune plan needs a read-only LIST).
    Safety: COMMIT publishes everything in the live version, and REMOVE takes effect immediately. If the Workspace already has a live
    version (someone is working in it and has unpublished changes), stop unless force=True. Prune only removes files that are
    published (in head), never files that exist only in someone's live version.
    """
    live = f"snow://workspace/{ws}/versions/live/"
    files = list(iter_files())
    local_paths = [f.relative_to(ROOT).as_posix() for f in files]

    def prune_candidates(version: str = "head") -> list[str]:
        rows = session.sql(f"LIST 'snow://workspace/{ws}/versions/{version}/'").collect()
        remote = [remote_relative_path(str(r[0]), version) for r in rows]
        return files_to_prune([r for r in remote if r], local_paths)

    if dry_run:
        for rel in local_paths:
            print(f"would upload: {rel}")
        would_remove = 0
        if prune:
            # Only published files (head) are prune candidates; a missing Workspace has nothing to prune
            try:
                candidates = prune_candidates("head")
            except Exception as e:  # noqa: BLE001
                if "does not exist" not in str(e).lower():
                    raise
                candidates = []
            if has_live_version(session, ws):
                print(f"note: {ws} has a live version (unpublished changes); a real run stops unless --force is given")
            for rel in candidates:
                print(f"would remove: {rel}")
            would_remove = len(candidates)
        print(f"dry run: {len(files)} files would be uploaded; nothing was changed")
        return {"uploaded": len(files), "removed": would_remove, "head": 0}

    warning = role_warning(session.sql("SELECT CURRENT_ROLE()").collect()[0][0], ws)
    if warning:
        print(warning, file=sys.stderr)
    if not force and has_live_version(session, ws):
        raise UnpublishedChangesError(
            f"{ws} has a live version: someone has unpublished changes (uploads or draft edits). Syncing now would publish "
            "their changes with COMMIT and could overwrite their files. Ask them to publish or discard their changes, or re-run "
            "with --force if you are sure."
        )
    session.sql(f"CREATE WORKSPACE IF NOT EXISTS {ws}").collect()
    to_prune = prune_candidates("head") if prune else []  # decide before uploading, from published files only
    try:
        session.sql(f"ALTER WORKSPACE {ws} ADD LIVE VERSION FROM LAST").collect()
    except Exception as e:  # noqa: BLE001
        if not is_live_version_exists_error(str(e)):
            raise
    n = 0
    for f in files:
        rel = f.relative_to(ROOT).parent.as_posix()
        dest = live if rel == "." else f"{live}{rel}/"
        session.file.put(str(f), dest, auto_compress=False, overwrite=True)
        n += 1
    removed = 0
    if prune:
        for rel in to_prune:
            session.sql(f"REMOVE '{live}{rel.replace(chr(39), chr(39) * 2)}'").collect()
            print(f"removed: {rel}")
            removed += 1
    print(session.sql(f"ALTER WORKSPACE {ws} COMMIT").collect()[0][0])
    head = session.sql(f"LIST 'snow://workspace/{ws}/versions/head/'").collect()
    print(f"uploaded {n} files; removed {removed} files; head has {len(head)} files")
    return {"uploaded": n, "removed": removed, "head": len(head)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", default="DETECTION_ML_STUDY.PUBLIC.DETECTION_ML_JA")
    ap.add_argument("--prune", action="store_true", help="remove remote files under the targets that are not in the local file set")
    ap.add_argument("--dry-run", action="store_true", help="print what would be uploaded / removed without changing the Workspace")
    ap.add_argument("--force", action="store_true", help="sync even if the Workspace has unpublished changes (a live version)")
    a = ap.parse_args(argv)
    session = None if (a.dry_run and not a.prune) else get_session()
    try:
        sync(session, a.workspace, prune=a.prune, dry_run=a.dry_run, force=a.force)
    except UnpublishedChangesError as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
