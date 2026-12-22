"""Build the Step Code import package from a fixed list of source files."""
from pathlib import Path
import io, zipfile, hashlib

ROOT = Path(__file__).resolve().parent
MEMBERS = ("step.plugin.json", "skills/codeverify-lab/SKILL.md", "start.sh", "portable.py",
           "project_scope.py", "puzzle_check.py", "billing_check.py")


def archive():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in MEMBERS:
            p = ROOT / name
            if p.resolve() != p or not p.is_file():
                raise ValueError("缺少原始文件或含链接")
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, p.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    return out.getvalue()


if __name__ == "__main__":
    data = archive()
    file = ROOT / "codeverify-lab-0.5.1-rc.4.zip"
    if file.exists() or file.is_symlink():
        if file.is_symlink() or file.read_bytes() != data:
            raise SystemExit("已有同名文件，先保留并移走后再打包")
    else:
        with file.open("xb") as stream:
            stream.write(data)
    print(file.name, hashlib.sha256(data).hexdigest())
