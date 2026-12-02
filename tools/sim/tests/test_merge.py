"""Two clones merged with the union driver give the same index content."""

import os
import random
import shutil
import subprocess

from helpers import attempt, fact, problem
from kimemory import index, store

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def git(cwd, *args):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, env=env,
                          capture_output=True, text=True).stdout


def make_base(tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    git(base, "init", "-q", "-b", "main")
    (base / ".gitattributes").write_text("events*.jsonl merge=union\n")
    (base / ".gitignore").write_text("kimemory.db\nkimemory.db-*\n.kimemory.lock\n")
    store.append([fact("shared"), problem("shared problem")], base)
    git(base, "add", "-A")
    git(base, "commit", "-q", "-m", "base")
    return base


def clone(base, path):
    shutil.copytree(base, path)
    return path


def write_some(root, tag, n=30):
    events = []
    for i in range(n):
        p = problem(f"{tag} problem {i}")
        events += [p, attempt(p["id"]), fact(f"{tag} fact {i}")]
    for e in events:
        store.append([e], root)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", tag)


def merged_hash(path, other):
    git(path, "pull", "-q", "--no-rebase", "--no-edit", str(other), "main")
    result = index.rebuild(path)
    assert result["broken"] == []
    return result["hash"], result["events"]


def test_union_merge_both_orders_same_hash(tmp_path, monkeypatch):
    base = make_base(tmp_path)
    a = clone(base, tmp_path / "a")
    b = clone(base, tmp_path / "b")
    write_some(a, "a")
    write_some(b, "b")
    a2, b2 = clone(a, tmp_path / "a2"), clone(b, tmp_path / "b2")
    ha, na = merged_hash(a2, b)
    hb, nb = merged_hash(b2, a)
    assert (a2 / "events.jsonl").read_bytes() != (b2 / "events.jsonl").read_bytes()
    assert ha == hb and na == nb == 2 + 2 * 90


def test_both_clones_create_same_new_segment(tmp_path, monkeypatch):
    base = make_base(tmp_path)
    monkeypatch.setattr(store, "ROTATE_BYTES", (base / "events.jsonl").stat().st_size)
    a = clone(base, tmp_path / "a")
    b = clone(base, tmp_path / "b")
    write_some(a, "a", 5)
    write_some(b, "b", 5)
    assert (a / "events-0002.jsonl").exists() and (b / "events-0002.jsonl").exists()
    a2, b2 = clone(a, tmp_path / "a2"), clone(b, tmp_path / "b2")
    ha, _ = merged_hash(a2, b)
    hb, _ = merged_hash(b2, a)
    assert ha == hb
    assert "<<<<<<<" not in (a2 / "events-0002.jsonl").read_text()


def test_property_random_line_order_same_hash(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    events = []
    for i in range(40):
        p = problem(f"p{i}")
        events += [p, attempt(p["id"]), fact(f"f{i}")]
    lines = [store.encode(e) for e in events]
    rng = random.Random(1234)
    hashes = set()
    for trial in range(200):
        shuffled = lines + rng.sample(lines, rng.randint(0, 10))
        rng.shuffle(shuffled)
        root = tmp_path / f"t{trial}"
        root.mkdir()
        split = rng.randint(0, len(shuffled))
        (root / "events.jsonl").write_bytes(b"".join(shuffled[:split]))
        if split < len(shuffled):
            (root / "events-0002.jsonl").write_bytes(b"".join(shuffled[split:]))
        hashes.add(index.rebuild(root)["hash"])
        shutil.rmtree(root)
    assert len(hashes) == 1
