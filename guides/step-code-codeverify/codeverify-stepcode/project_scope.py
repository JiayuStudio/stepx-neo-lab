"""One locally approved read-only root. No MCP method writes these settings."""
from contextlib import contextmanager
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import stat
import unicodedata

HOME = Path.home()
LAB = HOME / "CodeVerify-Lab"
INBOX = LAB / "inbox"
GRANT = ".approved-root"
KEY = ".approval-key"
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
RISKY = re.compile(r"credential|secret|private[-_ ]?key|access[-_ ]?key|api[-_ ]?key|password|passwd|token|auth|cookie|keychain|keyring|id_rsa|id_ed25519|login|account|identity|passport|wallet|账户|账号|密钥|口令|凭据|密码|银行卡|身份证|登录|登入|令牌", re.I)
BLOCKED = {"codeverify-lab", "library", "applications", "public", "shared", "icloud drive", "mobile documents",
           "cloudstorage", "keychains", "mail", "photos library.photoslibrary", "dropbox", "onedrive"}
BROAD = {"desktop", "downloads", "documents", "pictures", "movies", "music", "agent work space", "projects",
         "桌面", "文稿", "下载", "文档", "图片", "音乐", "视频"}


def check(ok, message="授权目录或配置已变化，请从可信源码重新授权"):
    if not ok:
        raise ValueError(message)


def name_ok(part):
    text = unicodedata.normalize("NFKC", part)
    return (text and not text.startswith(".") and text.isprintable() and ":" not in text
            and "\\" not in text and not RISKY.search(text))


def identity(info):
    return [info.st_dev, info.st_ino, getattr(info, "st_birthtime", None)]


@contextmanager
def directory(root):
    check(root.is_absolute() and ".." not in root.parts)
    fd = os.open("/", DIR)
    try:
        for part in root.parts[1:]:
            child = os.open(part, DIR, dir_fd=fd)
            os.close(fd)
            fd = child
        s = os.fstat(fd)
        check(s.st_uid == os.getuid() and not s.st_mode & 0o022, "目录须归当前用户所有且他人不可写")
        yield fd
    finally:
        os.close(fd)


def validate(root, *, project):
    if project:
        check(root.is_relative_to(HOME), "请选择主目录内的独立项目子目录")
        parts = root.relative_to(HOME).parts
        norm = [unicodedata.normalize("NFKC", p).casefold().strip() for p in parts]
        check(len(parts) >= 2 and all(map(name_ok, parts)) and not set(norm) & BLOCKED
              and norm[-1] not in BROAD and not root.is_relative_to(LAB),
              "拒绝主目录、通用目录、敏感目录或隐藏目录，请选择专用项目子目录")
    else:
        check(root == INBOX)
    with directory(root) as fd:
        if project:
            # Count top-level entries only. Never descend into other files.
            with os.scandir(fd) as entries:
                for index, _ in enumerate(entries):
                    check(index < 4096, "项目根目录直接包含的项目超过 4096，请缩小授权范围")
        return identity(os.fstat(fd))


def read_record(lab, name):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=lab)
    try:
        s = os.fstat(fd)
        check(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and s.st_uid == os.getuid()
              and stat.S_IMODE(s.st_mode) == 0o400 and 0 < s.st_size <= 16384)
        data = os.read(fd, 16385)
        end = os.fstat(fd)
        check(len(data) == s.st_size and end.st_ctime_ns == s.st_ctime_ns)
        return data
    finally:
        os.close(fd)


def write_record(lab, name, data):
    fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o400, dir_fd=lab)
    try:
        check(os.write(fd, data) == len(data))
        os.fsync(fd)
    finally:
        os.close(fd)


def authorize(project=None):
    root = INBOX if project is None else project
    pin = validate(root, project=project is not None)
    with directory(LAB) as lab:
        try:
            key = read_record(lab, KEY)
        except FileNotFoundError:
            write_record(lab, KEY, secrets.token_bytes(32))
            key = read_record(lab, KEY)
        check(len(key) == 32)
        try:
            old = os.stat(GRANT, dir_fd=lab, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            check(stat.S_ISREG(old.st_mode) and old.st_nlink == 1 and old.st_uid == os.getuid())
        temp = ".approval-" + secrets.token_hex(16)
        record = dict(project=project is not None, path=str(root), pin=pin, revision=secrets.token_hex(16))
        body = json.dumps(record, separators=(",", ":")).encode()
        write_record(lab, temp, hmac.digest(key, body, "sha256") + body)
        os.replace(temp, GRANT, src_dir_fd=lab, dst_dir_fd=lab)
        os.fsync(lab)


def load():
    with directory(LAB) as lab:
        key, record = read_record(lab, KEY), read_record(lab, GRANT)
    mac, body = record[:32], record[32:]
    check(len(key) == 32 and hmac.compare_digest(hmac.digest(key, body, "sha256"), mac))
    return json.loads(body)


@contextmanager
def approved():
    record = load()
    root = Path(record["path"])
    check(validate(root, project=record["project"]) == record["pin"])
    with directory(root) as anchor:
        check(identity(os.fstat(anchor)) == record["pin"])

        def current():
            try:
                with directory(root) as now:
                    return load() == record and identity(os.fstat(now)) == record["pin"]
            except (OSError, ValueError):
                return False

        yield root, anchor, current
