import subprocess

import pytest

import publish


def sh(*args, cwd=None):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def git_env(monkeypatch):
    for k, v in {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@x", "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@x"}.items():
        monkeypatch.setenv(k, v)


@pytest.fixture
def world(tmp_path, monkeypatch):
    git_env(monkeypatch)
    bare = tmp_path / "public.git"
    sh("git", "init", "-q", "--bare", "-b", "main", str(bare))
    seed = tmp_path / "seed"
    sh("git", "clone", "-q", str(bare), str(seed))
    (seed / "LICENSE").write_text("keep me\n")
    (seed / "README.md").write_text("old readme\n")
    (seed / "Español").mkdir()
    (seed / "Español" / "old.epub").write_bytes(b"old")
    sh("git", "add", "-A", cwd=seed)
    sh("git", "commit", "-q", "-m", "seed", cwd=seed)
    sh("git", "push", "-q", "origin", "HEAD:main", cwd=seed)
    clone = tmp_path / "clone"
    sh("git", "clone", "-q", str(bare), str(clone))
    proj = tmp_path / "proj"
    for rel, data in {
        "README.md": "new readme", "README.es.md": "nuevo", "QUEUE.md": "- [ ] x", "DECISIONS.md": "private",
        "glossary.es.tsv": "a\tb", "glossary.zh.tsv": "a\tb", "notes.txt": "private",
        "reports/audit-x.md": "report", "reports/.hidden": "x", "reports/x.tmp": "x",
        "Español/book.epub": "es", "Chinese/book.epub": "zh", "English, Original/en.epub": "en",
        "work/b/es/batch-0001.json": "{}", "inbox/secret.pdf": "pdf", "scripts/publish.py": "code",
        "AUTODEV.md": "private",
    }.items():
        p = proj / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(data)
    return {"bare": bare, "clone": clone, "proj": proj, "seed": seed, "tmp": tmp_path}


def remote_files(w):
    out = sh("git", "-c", "core.quotepath=false", "ls-tree", "-r", "--name-only", "main", cwd=w["bare"])
    return set(out.splitlines())


def run(w, **kw):
    msgs = []
    rc = publish.publish(w["clone"], root=w["proj"], log=msgs.append, **kw)
    return rc, msgs


def test_only_whitelisted_files_are_published(world):
    rc, msgs = run(world)
    assert rc == 0
    files = remote_files(world)
    assert files == {
        "LICENSE", "README.md", "README.es.md", "QUEUE.md", "glossary.es.tsv", "glossary.zh.tsv",
        "reports/audit-x.md", "Español/book.epub", "Español/old.epub", "Chinese/book.epub", "English, Original/en.epub",
    }
    assert sh("git", "show", "main:README.md", cwd=world["bare"]) == "new readme"


def test_normal_commit_on_top_of_history_with_trailer(world):
    before = sh("git", "rev-parse", "main", cwd=world["bare"])
    run(world)
    log = sh("git", "log", "--format=%H %P", "main", cwd=world["bare"]).splitlines()
    assert len(log) == 2 and log[0].split()[1] == before
    body = sh("git", "log", "-1", "--format=%B", "main", cwd=world["bare"])
    assert "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" in body


def test_nothing_changed_nothing_pushed(world):
    run(world)
    head = sh("git", "rev-parse", "main", cwd=world["bare"])
    rc, msgs = run(world)
    assert rc == 0 and any("nothing changed" in m for m in msgs)
    assert sh("git", "rev-parse", "main", cwd=world["bare"]) == head


def test_change_in_one_file_commits_only_that(world):
    run(world)
    (world["proj"] / "reports" / "audit-x.md").write_text("report v2")
    (world["proj"] / "DECISIONS.md").write_text("private v2")
    run(world)
    changed = sh("git", "show", "--name-only", "--format=", "main", cwd=world["bare"]).splitlines()
    assert changed == ["reports/audit-x.md"]


def test_never_deletes_without_prune_and_prune_removes_only_public_dirs(world):
    run(world)
    assert "Español/old.epub" in remote_files(world)
    (world["proj"] / "Español" / "book.epub").write_text("es2")
    run(world, prune=True)
    files = remote_files(world)
    assert "Español/old.epub" not in files and "LICENSE" in files


def test_secret_in_a_public_file_refuses(world):
    (world["proj"] / "reports" / "audit-x.md").write_text("key AIza" + "A" * 35)
    head = sh("git", "rev-parse", "main", cwd=world["bare"])
    rc, msgs = run(world)
    assert rc == 2 and "REFUSED" in msgs[0] and "AIza" not in " ".join(msgs)
    assert sh("git", "rev-parse", "main", cwd=world["bare"]) == head


def test_env_secret_value_refuses_without_printing_it(world):
    (world["proj"] / "QUEUE.md").write_text("oops hunter2hunter2 here")
    msgs = []
    rc = publish.publish(world["clone"], root=world["proj"], log=msgs.append,
                         environ={"GEMINI_API_KEY_TRANSLATIONS": "hunter2hunter2"})
    assert rc == 2 and "hunter2" not in " ".join(msgs)


def test_remote_moved_ahead_rebases_and_never_forces(world):
    run(world)
    seed = world["seed"]
    sh("git", "pull", "-q", "origin", "main", cwd=seed)
    (seed / "LICENSE").write_text("changed upstream\n")
    sh("git", "commit", "-qam", "upstream", cwd=seed)
    sh("git", "push", "-q", "origin", "HEAD:main", cwd=seed)
    upstream = sh("git", "rev-parse", "main", cwd=world["bare"])
    (world["proj"] / "QUEUE.md").write_text("- [x] x")
    rc, _ = run(world)
    assert rc == 0
    parents = sh("git", "log", "--format=%H", "main", cwd=world["bare"]).splitlines()
    assert upstream in parents                      # upstream history is intact
    assert sh("git", "show", "main:LICENSE", cwd=world["bare"]) == "changed upstream"
    assert sh("git", "show", "main:QUEUE.md", cwd=world["bare"]) == "- [x] x"


def test_dry_run_and_no_push(world):
    head = sh("git", "rev-parse", "main", cwd=world["bare"])
    rc, msgs = run(world, dry_run=True)
    assert rc == 0 and any("dry run" in m for m in msgs)
    assert not (world["clone"] / "QUEUE.md").exists()
    run(world, push=False)
    assert sh("git", "rev-parse", "main", cwd=world["bare"]) == head
    assert sh("git", "log", "-1", "--format=%s", cwd=world["clone"]).startswith("Update translations")


def test_whitelist_helpers():
    from pathlib import Path
    assert publish.is_public(Path("Chinese/a/b.epub")) and publish.is_public(Path("glossary.zh.tsv"))
    assert not publish.is_public(Path("work/x.json")) and not publish.is_public(Path("inbox/a.pdf"))
    assert not publish.is_public(Path("reports/.x")) and not publish.is_public(Path("SPEC.md"))
