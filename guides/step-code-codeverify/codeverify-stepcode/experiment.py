"""Paired experiment. No agent, model, private file or network required."""
import hashlib
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import portable as cv


def compare():
    results = []
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        for tag in ("wrong", "ok"):
            bad = tag == "wrong"
            cases = [(cv.write_box(work / f"box_{tag}.stl", (40, 30, 20.3 if bad else 20)), cv.BOX_RULES)]
            if cv.capabilities()["pillow"]:
                cases.append((cv.write_photo(work / f"photo_{tag}.jpg", (640, 400 if bad else 480)), cv.PHOTO_RULES))
            for ext in ("xlsx", "pptx"):
                path = work / f"sample_{tag}.{ext}"
                cv.fixture(path, ext, bad)
                cases.append((path, {}))
            path = work / f"data_{tag}.json"
            path.write_bytes(b'{"n":' if bad else b'{"n":2}')
            cases.append((path, {}))
            for path, rules in cases:
                original = hashlib.sha256(path.read_bytes()).digest()
                plain = cv.run([str(path)])
                scoped = cv.run([str(path)], rules)
                if original != hashlib.sha256(path.read_bytes()).digest():
                    raise RuntimeError("输入在两组测量间已改变")
                a, b = plain["status"], scoped["status"]
                expected_a = "review" if rules else ("fail" if bad else "pass")
                expected_b = "fail" if bad else ("review" if rules else "pass")
                if (a,b) != (expected_a,expected_b) or (not bad and not scoped["items"][0]["details"]["technical_pass"]):
                    raise RuntimeError(f"{path.name} 与预期不符，请查验")
                print(f"{path.name:24}  {a:8}  {b:8}")
                if bad:
                    results.append((a,b))
    if not cv.capabilities()["pillow"]:
        print("未安装 Pillow，照片样本未计入。")
    for name, series in zip(("仅交付文件", "附加验收条件"), zip(*results)):
        print(f"{name}  明确检出 {series.count('fail')}/{len(results)}")


def boundary():
    # Check every integer height, in hundredths of a millimetre, in a bounded domain.
    # Independently enumerate expected acceptances and the two predicate variants.
    domain = range(0, 4001)
    expected = {n for n in domain if 1995 <= n <= 2005}
    actual = {n for n in domain if abs(n - 2000) <= 5}
    mutated = {n for n in domain if abs(n - 2000) < 5}
    if expected != actual or (expected ^ mutated) != {1995, 2005}:
        raise RuntimeError("边界条件发生变化")
    print("穷举 4,001 个高度，包含边界的整数判断与允许区间一致。改为严格小于会错拒 19.95 和 20.05。")
    # Exercise the same boundaries in real binary STL files, not just in arithmetic.
    with tempfile.TemporaryDirectory() as temp:
        for n in (1994, 1995, 2000, 2005, 2006):
            box = cv.write_box(Path(temp) / "boundary.stl", (40, 30, n / 100))
            result = cv.run([str(box)], cv.BOX_RULES)
            if result["status"] != ("review" if n in expected else "fail"):
                raise RuntimeError(f"STL 边界复测失败，{n/100} mm")
    print("五份二进制 STL 边界样本符合预期。")


if __name__ == "__main__":
    print("文件                      只给文件    带条件")
    compare()
    boundary()
