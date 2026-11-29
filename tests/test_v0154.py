"""0.15.4 — 메모장 탭마다 '자세히', 코드 주석 정리"""

import ast
import glob
import io
import os
import re
import tokenize

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION_TAG = re.compile(r"(?<![\d.])[01]\.\d{1,2}\.\d{1,2}(?!\d|\.\d)|\d차\b")   # 127.0.0.1 같은 주소는 빼고


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


# ================================================================ 자세히
def test_notes_capture_has_detail_button_for_every_tab():
    notes = read("static", "js", "notes.js")
    assert "capture-more" in notes and "'자세히'" in notes
    assert "async detail(kind, text" in notes
    for kind in ("'todo'", "'memo'", "'goal'", "'project'"):
        assert f"kind === {kind}" in notes.split("async detail(")[1].split("\n  }\n")[0]
    assert "this.onAddUndated({ title: text, urgent })" in notes


def test_undated_todo_opens_full_item_form_without_dates():
    main = read("static", "js", "main.js")
    hook = main.split("onAddUndated:")[1].split("\n  },")[0]
    assert "mode: 'create'" in hook and "ctxDate: null" in hook and "dates: []" in hook


def test_goal_and_memo_take_the_typed_title():
    notes = read("static", "js", "notes.js")
    assert "async createMemo(title = '')" in notes
    assert "title: initial = ''" in notes


def test_wishlist_detail_form_for_new_item():
    wish = read("static", "js", "wishlist.js")
    assert "capture-more" in wish and "new: true" in wish
    assert "api.createWish" in wish.split("function create(")[1]
    assert "'넣기'" in wish


def test_capture_row_layout():
    css = read("static", "css", "style.css")
    assert ".capture-field {" in css and ".btn.capture-more { flex: none;" in css


# ================================================================ 주석에 버전 꼬리표가 없다
def js_comments(src):
    src = re.sub(r"'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|`(?:\\.|[^`\\])*`", "''", src)
    return re.findall(r"/\*.*?\*/", src, flags=re.DOTALL) + re.findall(r"(?m)(?:^|[\s;,{}()])//[^\n]*", src)


def py_comments(src):
    out = [t.string for t in tokenize.generate_tokens(io.StringIO(src).readline) if t.type == tokenize.COMMENT]
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            doc = ast.get_docstring(node)
            if doc:
                out.append(doc)
    out += re.findall(r"--[^\n]*", src.split("SCHEMA = ")[1].split('"""')[1]) if "SCHEMA = " in src else []
    return out


def test_no_version_tags_in_js_comments():
    files = glob.glob(os.path.join(ROOT, "static", "js", "*.js")) + [os.path.join(ROOT, "static", "widget", "scriptable-widget.js")]
    bad = [(os.path.basename(f), c[:80]) for f in files for c in js_comments(read(f)) if VERSION_TAG.search(c)]
    assert not bad


def test_no_version_tags_in_py_comments():
    bad = [(os.path.basename(f), c[:80]) for f in glob.glob(os.path.join(ROOT, "*.py")) for c in py_comments(read(f)) if VERSION_TAG.search(c)]
    assert not bad


def test_no_version_tags_in_css_and_template_comments():
    bad = [c[:80] for c in re.findall(r"/\*.*?\*/", read("static", "css", "style.css"), flags=re.DOTALL) if VERSION_TAG.search(c)]
    for f in glob.glob(os.path.join(ROOT, "templates", "*.html")):
        src = read(f)
        found = re.findall(r"<!--.*?-->", src, flags=re.DOTALL) + re.findall(r"\{#.*?#\}", src, flags=re.DOTALL) + re.findall(r"(?m)\s//[^\n]*", src)
        bad += [c[:80] for c in found if VERSION_TAG.search(c) and "FullCalendar v" not in c]
    assert not bad
