"""Opt-in setup for the Step Code demo. Use only with a trusted source package."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import argparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import project_scope as access

ROOT = Path(__file__).resolve().parent
LAB = Path.home() / "CodeVerify-Lab"
MARKER = "codeverify-lab-0.5.0"


def setup(project, revoke):
    if sys.version_info < (3, 11) or os.name != "posix":
        sys.exit("插件示例需要 macOS 或兼容的 POSIX 环境和 Python 3.11 以上。")
    os.umask(0o077)
    if project is not None:
        access.validate(project, project=True)
    if revoke:
        access.authorize()
        print("已撤销项目授权。旧连接停止受理，请重开会话。")
        return
    venv = LAB / ".venv"
    py = venv / "bin/python"
    inbox = LAB / "inbox"
    marker = LAB / ".edition"
    if LAB.is_symlink() or LAB.exists():
        if (LAB.is_symlink() or not LAB.is_dir() or marker.is_symlink() or not marker.is_file()
                or marker.stat().st_nlink != 1 or marker.stat().st_size != len(MARKER)
                or marker.read_text() != MARKER or venv.is_symlink() or inbox.is_symlink()
                or (inbox.exists() and not inbox.is_dir()) or not py.is_file()):
            sys.exit("主目录下已有其他 CodeVerify-Lab。保留原样，请先检查目录。")
        print("复用现有实验环境，跳过安装。")
    else:
        LAB.mkdir(mode=0o700)
        try:
            print("在主目录的 CodeVerify-Lab 中准备独立环境，仅安装公开依赖。", flush=True)
            if shutil.which("uv"):
                subprocess.run(["uv", "venv", "--no-project", "--python", sys.executable, str(venv)], check=True)
                installer = ["uv", "pip", "install", "--python", str(py)]
            else:
                subprocess.run([sys.executable, "-IB", "-m", "venv", str(venv)], check=True)
                installer = [str(py), "-IB", "-m", "pip", "install"]
            subprocess.run(installer + ["--only-binary", ":all:", "-r", str(ROOT/"requirements.txt")], check=True)
            subprocess.run([str(py), "-IB", "-c", "from mcp.server.fastmcp import FastMCP; import PIL"], check=True)
            inbox.mkdir()
            marker.write_text(MARKER)
        except BaseException:
            if venv.is_dir() and not venv.is_symlink():
                shutil.rmtree(venv)
            if not any(LAB.iterdir()):
                LAB.rmdir()
            raise
    inbox.mkdir(mode=0o700, exist_ok=True)
    access.authorize(project)
    print("仅授权只读检查目录", project or inbox)
    print("运行 python3 -IB pack.py，在 Step Code 导入插件并开新会话。")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="一次只授权一个目录。不带选项时使用独立 inbox。")
    choice = cli.add_mutually_exclusive_group()
    choice.add_argument("--project", type=Path, help="已存在的独立项目绝对路径")
    choice.add_argument("--revoke", action="store_true", help="撤销项目授权，恢复 inbox")
    args = cli.parse_args()
    try:
        setup(args.project, args.revoke)
    except (OSError, ValueError) as exc:
        sys.exit("未更改授权，请检查目录、权限和环境。" + (str(exc) if isinstance(exc, ValueError) else ""))
