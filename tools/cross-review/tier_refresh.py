#!/usr/bin/env python3
"""층 표 주간 갱신 작업. 소유자 Mac의 launchd가 주 1회 부른다.

자동으로 고치는 것은 하나뿐이다: 고정 ID 칸을 같은 패밀리·같은 계열·같은 접미의 더 새 버전으로 바꾼다.
후보는 그 CLI의 모델 목록과 층 표 「출처」의 공식 문서에 모두 있어야 한다. 계열을 올리거나 최상위 계열로
가는 일, 새 계열, effort 칸은 고치지 않고 알리기만 한다. headless 에이전트는 쓰지 않는다.
"""
import argparse
import hashlib
import os
import re
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXCLUDE_MARKERS = ("fast", "preview", "experimental", "mini", "nano", "build-fast", "lite")
MAX_DOC = 1 << 20


def load_lib(expected=None):
    path = HERE / "cross_review.py"
    if expected and hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit("tier_refresh: cross_review.py의 sha256이 설치 때와 다르다")
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))  # -I가 스크립트 폴더를 빼므로 설치 폴더(0700)만 더한다
    import cross_review
    return cross_review


def row_tool(row, config):
    for tool, name in config["rows"].items():
        if row == name or row.startswith(name + "·"):
            return tool
    return None


def strip_effort(model_id, levels):
    """levels는 리뷰 선택기와 같은 lib.EFFORT_ORDER다."""
    for level in levels:
        if model_id.endswith("-" + level):
            return model_id[:-len(level) - 1]
    return None


def excluded_marker(model_id):
    return any(re.search(rf"(^|-){re.escape(m)}(-|$)", model_id) for m in EXCLUDE_MARKERS)


def doc_ids(docs):
    """문서에 나온 모델 ID 토큰. 부분 문자열이 아니라 낱말 단위로 맞춘다."""
    found = set()
    for text in docs.values():
        found |= {t.rstrip(".-") for t in re.findall(r"[a-z0-9][a-z0-9.\-]*", text.lower())}
    return found


def in_docs(candidate, placeholder, ids, levels):
    if candidate in ids:
        return True
    return placeholder and any(f"{candidate}-{level}" in ids for level in levels)


def usable_efforts(lib, tool, template, efforts, lists, config):
    """effort 열마다 choose_effort로 고를 수 있는지. {열: 쓸 수 있음}."""
    levels = lib.effort_levels(tool, template, lists)
    return {col: bool(lib.choose_effort(value, levels, config)[0]) for col, value in efforts.items()
            if col in lib.EFFORT_COLUMNS and value}


def refresh_plan(lib, tiers, lists, docs, config):
    """([(행, 열, 옛 값, 새 값)], [알림]). docs는 {URL: 본문}."""
    notes, edits = [], []
    models = tiers["models"]
    documented = doc_ids(docs)
    # 1. 어느 칸이든 최상위 계열이면 아무것도 고치지 않는다.
    tops = []
    for row in models["order"]:
        for col, value in models["rows"][row].items():
            if value and lib.series_of(value.replace("<effort>", "high"), config) and \
                    lib.top_problem(value.replace("<effort>", "high"), config) == "최상위 모델":
                tops.append(f"{row}/{col}={value}")
    if tops:
        return [], [f"층 표에 최상위 계열 칸이 있다. 고치지 않는다: {', '.join(tops)}"]
    # 2. effort 칸이 그 모델의 최상위 단계면 알린다(effort 칸은 고치지 않는다).
    for row in models["order"]:
        tool = row_tool(row, config)
        template = models["rows"][row].get("무거움")
        efforts = tiers["efforts"]["rows"].get(row) or {}
        if not tool or not template:
            continue
        levels = lib.effort_levels(tool, template, lists)
        if not levels:
            continue
        top = sorted({x for x in levels if x in lib.EFFORT_ORDER}, key=lib.EFFORT_ORDER.index)[-1:]
        for col, value in efforts.items():
            if top and value == top[0]:
                notes.append(f"{row} effort {col} 칸이 최상위 단계({value})다. 고치지 않는다")
    # 3. 순위 목록에 없는 새 계열은 알리기만 한다(이름, 본 곳, 층 표의 지금 값).
    newest = {}
    for row in models["order"]:
        for value in models["rows"][row].values():
            info = lib.series_of((value or "").replace("<effort>", "high"), config)
            if info and info[2]:
                newest[info[0]] = max(newest.get(info[0], ()), info[2])
    seen = set()
    sightings = [(m, f"{tool} 목록") for tool, (ids, _) in lists.items() for m in ids]
    for url, text in docs.items():
        sightings += [(m, url) for m in set(re.findall(r"[a-z][a-z0-9.\-]*\d[a-z0-9.\-]*", text.lower()))]
    for model_id, where in sightings:
        info = lib.series_of(model_id, config)
        if not info or info[2] < newest.get(info[0], ()):
            continue
        family, series = info[0], info[1]
        if series in config["series"][family]["rank"] or (family, series) in seen:
            continue
        seen.add((family, series))
        current = ", ".join(f"{r}={models['rows'][r].get('무거움')}" for r in models["order"]
                            if lib.family_of((models["rows"][r].get("무거움") or "").replace("<effort>", "high"),
                                             config) == family)
        notes.append(f"새 계열 {series}({family}): {model_id}, 본 곳 {where}, 층 표 지금 값 {current or '없음'}. "
                     f"소유자가 정한 뒤 층 표를 고친다")
    # 4. 같은 계열의 더 새 버전.
    for row in models["order"]:
        tool = row_tool(row, config)
        if tool not in lists:
            continue
        ids = lists[tool][0]
        for col, template in models["rows"][row].items():
            if not template or col not in ("가벼움", "보통", "무거움"):
                continue
            placeholder = "<effort>" in template
            stem = template.split("-<effort>")[0] if placeholder else template
            info = lib.series_of(stem, config)
            if not info or not info[2]:
                continue  # 별칭은 계열을 따라가므로 고칠 것이 없다
            stems = {strip_effort(m, lib.EFFORT_ORDER) for m in ids} - {None} if placeholder else set(ids)
            if stem not in stems:
                notes.append(f"{row} {col} {template}: {tool} 목록에 없다")
            better = []
            for candidate in stems:
                cinfo = lib.series_of(candidate, config)
                if not cinfo or cinfo[0] != info[0] or cinfo[1] != info[1] or cinfo[3] != info[3]:
                    continue
                if cinfo[2] <= info[2] or excluded_marker(candidate):
                    continue
                if not in_docs(candidate, placeholder, documented, lib.EFFORT_ORDER):
                    notes.append(f"{row} {col}: 후보 {candidate}가 {tool} 목록에만 있고 문서에 없다")
                    continue
                better.append((cinfo[2], candidate))
            if not better:
                continue
            best = max(better)[0]
            winners = sorted(c for v, c in better if v == best)
            if len(winners) > 1:
                notes.append(f"{row} {col}: 후보가 모호하다({', '.join(winners)})")
                continue
            new = template.replace(stem, winners[0], 1)
            if lib.top_problem(new.replace("<effort>", "high"), config):
                notes.append(f"{row} {col}: 후보 {new}는 쓸 수 없는 계열이다")
                continue
            efforts = tiers["efforts"]["rows"].get(row) or tiers["efforts"]["rows"].get(config["rows"][tool]) or {}
            before = usable_efforts(lib, tool, template, efforts, lists, config)
            after = usable_efforts(lib, tool, new, efforts, lists, config)
            lost = [c for c, ok in before.items() if ok and not after.get(c)]
            if lost:
                notes.append(f"{row} {col}: 후보 {new}로는 effort {','.join(lost)} 열을 쓸 수 없다. 고치지 않는다")
                continue
            edits.append((row, col, template, new))
    return edits, notes


def apply_edits(text, tiers, edits, today):
    lines = text.splitlines(keepends=True)
    for row, col, old, new in edits:
        index, cell = tiers["models"]["pos"][(row, col)]
        parts = lines[index].split("|")
        if parts[cell + 1].count(old) != 1:
            raise ValueError(f"{row} {col} 칸을 바꾸지 못했다")
        parts[cell + 1] = parts[cell + 1].replace(old, new)
        lines[index] = "|".join(parts)
    if edits and tiers["date_line"] is not None:
        index = tiers["date_line"]
        lines[index] = re.sub(r"\d{4}-\d{2}-\d{2}", today, lines[index], count=1)
    return "".join(lines)


def backup(path, keep=10, stamp=None):
    path = Path(path)
    stamp = stamp or time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(path, path.with_name(f"{path.name}.{stamp}.bak"))
    olds = sorted(path.parent.glob(f"{path.name}.*.bak"))
    for old in olds[:-keep]:
        old.unlink()


class TableChanged(Exception):
    pass


def write_table(table, text, original=None):
    """층 표를 바꾼다. 심볼릭 링크면 링크를 두고 대상 파일을 바꾸며, 원래 파일 모드를 지킨다.
    original을 주면 쓰기 직전에 다시 읽어 그 사이 바뀌었으면 쓰지 않고 TableChanged를 낸다."""
    target = Path(os.path.realpath(table))
    if original is not None and target.read_text(encoding="utf-8") != original:
        raise TableChanged(str(target))
    mode = target.stat().st_mode & 0o7777
    backup(target)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.chmod(tmp, mode)
    tmp.replace(target)
    return target


def fetch_docs(urls, log):
    from urllib.request import Request, urlopen
    docs = {}
    for url in dict.fromkeys(urls):
        if not url.startswith("https://"):
            continue
        try:
            with urlopen(Request(url, headers={"User-Agent": "tier-refresh"}), timeout=30) as response:
                docs[url] = response.read(MAX_DOC).decode("utf-8", "replace")
        except OSError as error:
            log(f"문서를 가져오지 못함: {url} ({error})")
    return docs


def notify(run, message):
    run(["osascript", "-e", "on run argv", "-e", "display notification (item 1 of argv) with title (item 2 of argv)",
         "-e", "end run", message[:400], "층 표 갱신"], timeout=30)


def main(argv=None):
    parser = argparse.ArgumentParser(description="층 표 주간 갱신")
    parser.add_argument("--sha256")
    parser.add_argument("--lib-sha256")
    parser.add_argument("--config")
    parser.add_argument("--dry-run", action="store_true", help="계획만 출력하고 쓰지 않는다")
    args = parser.parse_args(argv)
    if args.sha256 and hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != args.sha256:
        return 1
    lib = load_lib(args.lib_sha256)
    paths = lib.default_paths()
    log = print if args.dry_run else lib.make_logger(paths["log"].with_name("tier-refresh.log"))
    config = lib.load_config(args.config or paths["config"])
    table = Path(config["tier_table"])
    text = table.read_text(encoding="utf-8")
    tiers = lib.parse_tables(text)
    run = lib.subprocess_runner
    lists = lib.read_model_lists(run, config)
    docs = fetch_docs(tiers["sources"], log)
    if tiers["sources"] and not docs:
        log("출처 문서를 하나도 가져오지 못했다. 고치지 않는다")
        edits, notes = [], ["출처 문서를 가져오지 못함"]
    else:
        edits, notes = refresh_plan(lib, tiers, lists, docs, config)
    for note in notes:
        log(note)
    if edits and not args.dry_run:
        try:
            write_table(table, apply_edits(text, tiers, edits, time.strftime("%Y-%m-%d")), original=text)
        except TableChanged:
            log("층 표가 읽은 뒤 바뀌었다. 고치지 않는다(다음 주에 다시 본다)")
            notes.append("층 표가 읽은 뒤 바뀌어 고치지 않음")
            edits = []
    summary = "; ".join(f"{row} {col}: {old} → {new}" for row, col, old, new in edits)
    for row, col, old, new in edits:
        log(f"{'계획' if args.dry_run else '바꿈'}: {row} {col}: {old} → {new}")
    if not args.dry_run and (edits or notes):
        message = (summary + ". Claude Code 행이면 클라우드 사본(계정 스킬)도 손으로 맞춘다. ") if edits else ""
        notify(run, message + (f"알림 {len(notes)}개는 로그를 본다" if notes else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
