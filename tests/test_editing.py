from prcrew.editing import PatchApplier, extract_code_block, parse_edit_blocks

RESPONSE = """Fix the loop bound.

src/taskflow/mod.py
```python
<<<<<<< SEARCH
    for i in range(n - 1):
        out.append(i)
=======
    for i in range(n):
        out.append(i)
>>>>>>> REPLACE
```
"""


def _repo(tmp_path):
    (tmp_path / "src" / "taskflow").mkdir(parents=True)
    (tmp_path / "src" / "taskflow" / "mod.py").write_text(
        "def f(n):\n    out = []\n    for i in range(n - 1):\n        out.append(i)\n    return out\n")
    return tmp_path


def test_parse_edit_blocks_reads_path_and_bodies():
    [edit] = parse_edit_blocks(RESPONSE)
    assert edit.path == "src/taskflow/mod.py"
    assert "range(n - 1)" in edit.search and "range(n)" in edit.replace


def test_apply_exact_edit(tmp_path):
    root = _repo(tmp_path)
    result = PatchApplier(root).apply(parse_edit_blocks(RESPONSE))
    assert result.ok and result.changed_files == ["src/taskflow/mod.py"]
    assert "range(n):" in (root / "src/taskflow/mod.py").read_text()


def test_fuzzy_match_reindents(tmp_path):
    root = _repo(tmp_path)
    unindented = RESPONSE.replace("    for i", "for i").replace("        out", "    out")
    result = PatchApplier(root).apply(parse_edit_blocks(unindented))
    assert result.ok
    assert "    for i in range(n):\n        out.append(i)" in (root / "src/taskflow/mod.py").read_text()


def test_syntax_error_rejects_whole_patch(tmp_path):
    root = _repo(tmp_path)
    broken = RESPONSE.replace("for i in range(n):", "for i in range(n)")
    result = PatchApplier(root).apply(parse_edit_blocks(broken))
    assert not result.ok and "SyntaxError" in result.errors[0]
    assert "range(n - 1)" in (root / "src/taskflow/mod.py").read_text()  # untouched: edits are atomic


def test_path_policy_blocks_writes_outside_src(tmp_path):
    root = _repo(tmp_path)
    escaping = RESPONSE.replace("src/taskflow/mod.py", "../outside.py")
    assert not PatchApplier(root).apply(parse_edit_blocks(escaping)).ok
    secret = "debug_token.txt\n<<<<<<< SEARCH\n=======\nsecret\n>>>>>>> REPLACE\n"
    assert not PatchApplier(root).apply(parse_edit_blocks(secret)).ok


def test_ambiguous_search_is_rejected(tmp_path):
    root = _repo(tmp_path)
    (root / "src/taskflow/mod.py").write_text("def f():\n    for i in x:\n        out.append(i)\n"
                                             "    for i in y:\n        out.append(i)\n")
    block = "src/taskflow/mod.py\n<<<<<<< SEARCH\n        out.append(i)\n=======\n        pass\n>>>>>>> REPLACE\n"
    result = PatchApplier(root).apply(parse_edit_blocks(block))
    assert not result.ok and "matches 2 places" in result.errors[0]


def test_empty_search_creates_regression_test(tmp_path):
    root = _repo(tmp_path)
    block = ("tests/test_crew_regression.py\n<<<<<<< SEARCH\n=======\n"
             "def test_x():\n    assert True\n>>>>>>> REPLACE\n")
    assert PatchApplier(root).apply(parse_edit_blocks(block)).ok


def test_extract_code_block_takes_last_block():
    assert extract_code_block("```python\na = 1\n```\ntext\n```python\nb = 2\n```") == "b = 2\n"
