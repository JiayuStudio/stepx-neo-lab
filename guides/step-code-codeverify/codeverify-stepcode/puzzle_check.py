"""Bounded, read-only Sokoban verification for JSON-decoded XSB boards.

No input is executed. Search states retain the exact player position and a
bitset of boxes. Only exhausting this graph proves an unsolvable board.
"""
from collections import deque
from time import monotonic

MAX_LEVELS = 32
MAX_SIDE = 48
MAX_CELLS = 1024
MAX_BOXES = 16
MAX_STATES = 40000
TOTAL_STATES = 150000
MAX_MOVES = 2048
TOTAL_MOVES = 8192
LEVEL_SECONDS = 0.35
TOTAL_SECONDS = 1.5
KEYS = ("map", "grid", "rows", "board", "layout", "tiles")
SYMBOLS = frozenset("# .@$*+")


def _levels(data):
    return data.get("levels") if isinstance(data, dict) else data


def _rows(item):
    if not isinstance(item, dict):
        return item
    fields = [key for key in KEYS if key in item]
    return item[fields[0]] if len(fields) == 1 else None


def recognizes(data):
    """Conservative dispatch only. Explicit kind=sokoban also accepts broken input."""
    levels = _levels(data)
    if not isinstance(levels, list) or not 1 <= len(levels) <= MAX_LEVELS:
        return False
    for item in levels:
        rows = _rows(item)
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_SIDE:
            return False
        if any(not isinstance(r, str) or len(r) > MAX_SIDE for r in rows):
            return False
        chars = set("".join(rows))
        if not (chars <= SYMBOLS and "#" in chars and chars & set("@+")
                and chars & set("$*") and chars & set(".+*")):
            return False
    return True


def _parse(rows):
    if rows is None:
        return "review", "关卡字段缺失或不唯一"
    if not isinstance(rows, list) or not rows:
        return "invalid", "需要非空的行字符串数组"
    if len(rows) > MAX_SIDE:
        return "review", "行数超过限制"
    if any(not isinstance(r, str) for r in rows):
        return "invalid", "关卡行必须是字符串"
    width = max(map(len, rows))
    if width > MAX_SIDE or width * len(rows) > MAX_CELLS:
        return "review", "地图尺寸超过限制"
    if any(not set(r) <= SYMBOLS for r in rows):
        return "invalid", "含非标准 XSB 字符"
    # Pad ragged rows. Spaces reachable from outside are void, not floor.
    stride = width + 2
    frame = " " * stride
    cells = frame + "".join(" " + r.ljust(width) + " " for r in rows) + frame
    players = [i for i, c in enumerate(cells) if c in "@+"]
    boxes = [i for i, c in enumerate(cells) if c in "$*"]
    goals = [i for i, c in enumerate(cells) if c in ".+*"]
    if len(players) != 1:
        return "invalid", f"玩家数为 {len(players)}，要求 1"
    if len(boxes) != len(goals) or not boxes:
        return "invalid", f"箱子 {len(boxes)} 个，目标 {len(goals)} 个，要求相等且非零"
    if len(boxes) > MAX_BOXES:
        return "review", "箱子数量超过限制"
    directions = ((-stride, "U"), (stride, "D"), (-1, "L"), (1, "R"))
    outside = {0}
    queue = deque([0])
    while queue:
        i = queue.popleft()
        for step, _ in directions:
            j = i + step
            if j < 0 or j >= len(cells) or j in outside:
                continue
            if abs(step) == 1 and j // stride != i // stride:
                continue
            if cells[j] == " ":
                outside.add(j)
                queue.append(j)
            elif cells[j] != "#":
                return "review", "地图边缘未封闭，外部空格与可行走区域无法可靠区分"
    floor = {i for i, c in enumerate(cells) if i not in outside and c != "#"}
    return None, (players[0], sum(1 << i for i in boxes),
                  sum(1 << i for i in goals), floor, directions)


def _search(board, budget, end, move_budget):
    player, boxes, goals, floor, directions = board
    start = (player, boxes)
    queue = deque([start])
    parents = {start: None}

    def outcome(status, reason, **extra):
        return dict(status=status, reason=reason, states=len(parents), **extra)

    expanded = 0
    while queue:
        if expanded % 64 == 0 and monotonic() >= end:
            return outcome("review", "达到搜索时间上限")
        expanded += 1
        node = queue.popleft()
        pos, boxes = node
        if boxes == goals:
            path = []
            pushes = 0
            while node != start:
                if len(path) >= move_budget:
                    return outcome("review", "走法长度超过输出限制")
                prev, letter = parents[node]
                path.append(letter)
                pushes += node[1] != prev[1]
                node = prev
            return outcome("solved", "找到可重放的走法", moves="".join(reversed(path)),
                           steps=len(path), pushes=pushes)
        for delta, letter in directions:
            nxt = pos + delta
            if nxt not in floor:
                continue
            after = boxes
            if boxes & (1 << nxt):
                dest = nxt + delta
                if dest not in floor or boxes & (1 << dest):
                    continue
                after = boxes ^ (1 << nxt) ^ (1 << dest)
            child = (nxt, after)
            if child in parents:
                continue
            if len(parents) >= budget:
                return outcome("review", "达到搜索状态上限")
            parents[child] = node, letter
            queue.append(child)
    return outcome("unsolvable", "已穷尽全部可达局面，仍有箱子不能同时到位")


def inspect_data(data: object, rules: dict) -> dict:
    """Report technical solvability only, not the behavior of a game engine."""
    levels = _levels(data)
    details = dict(technical_pass=False, levels=[], level_count=None)
    issues = []

    def result(status, summary):
        details["technical_pass"] = status == "pass"
        return dict(status=status, summary=summary, details=details, issues=issues)

    def issue(expected, actual, action):
        issues.append(dict(expected=expected, actual=actual, next=action))

    if not isinstance(rules, dict) or rules.get("kind", "sokoban") != "sokoban":
        return result("unsupported", "仅支持推箱子关卡")
    if "kind" not in rules and not recognizes(data):
        return result("unsupported", "未明确识别为标准 XSB 关卡")
    if len(rules) > 2 or any(k not in ("kind", "level_count") for k in rules):
        return result("unsupported", "不支持此验收字段")
    if "level_count" in rules and (type(rules["level_count"]) is not int or rules["level_count"] < 1):
        return result("unsupported", "level_count 必须为正整数")
    if not isinstance(levels, list) or not levels:
        issue("非空关卡数组", "缺失或为空", "检查 levels 的值")
        return result("fail", "关卡格式错误")
    details["level_count"] = len(levels)
    failed = pending = False
    if rules.get("level_count", len(levels)) != len(levels):
        expected = rules["level_count"]
        issue(expected if expected < 10**9 else "指定关数", len(levels), "按要求补齐或核对关卡")
        failed = True
    if len(levels) > MAX_LEVELS:
        issue(f"最多检查 {MAX_LEVELS} 关", len(levels), "分批复核")
        return result("fail" if failed else "review", "关数超限，未开始求解")

    end = monotonic() + TOTAL_SECONDS
    budget, moves_left = TOTAL_STATES, TOTAL_MOVES
    for index, item in enumerate(levels, 1):
        tick = monotonic()
        if budget <= 0 or tick >= end:
            row = dict(status="review", reason="达到整批检查上限")
        else:
            status, value = _parse(_rows(item))
            if status:
                row = dict(status=status, reason=value)
            else:
                row = _search(value, min(MAX_STATES, budget), min(end, tick + LEVEL_SECONDS),
                              min(MAX_MOVES, moves_left))
                budget -= row["states"]
                moves_left -= row.get("steps", 0)
        row["index"] = index
        details["levels"].append(row)
        state = row["status"]
        if state == "solved":
            continue
        pending |= state == "review"
        failed |= state in ("invalid", "unsolvable")
        action = {"review": "人工复核边界或分批求解", "invalid": "修正标准 XSB 格式",
                  "unsolvable": "调整布局后重新求解"}[state]
        issue(f"第 {index} 关符合格式且可解", row["reason"], action)
    counts = {s: sum(x["status"] == s for x in details["levels"])
              for s in ("solved", "unsolvable", "invalid", "review")}
    details.update(counts)
    summary = (f"已解 {counts['solved']} 关，无解 {counts['unsolvable']} 关，"
               f"格式错误 {counts['invalid']} 关，待复核 {counts['review']} 关")
    if rules.get("level_count", len(levels)) != len(levels):
        summary += "，总关数不符"
    return result("fail" if failed else "review" if pending else "pass", summary)
