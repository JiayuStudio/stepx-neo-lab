"""CodeVerify portable checks. All parsing is local. Use Python 3.11 or newer."""
import argparse
import ast
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import posixpath
import re
import stat
import struct
import sys
from typing import Any
import tempfile
from urllib.parse import unquote, urlsplit
import warnings
import xml.etree.ElementTree as ET
import zipfile


sys.path.insert(0, str(Path(__file__).resolve().parent))
import project_scope as access
import billing_check
import puzzle_check


class Rejected(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Rejected(message)


def mesh(data):
    require(len(data) >= 84, "二进制 STL 头不足")
    count, = struct.unpack_from("<I", data, 80)
    require(count and 84 + 50 * count == len(data), "二进制 STL 面数与文件长度不符或格式不支持")
    require(count <= 100_000, "超过本轻量检查器单件 10 万面上限，需独立网格检查")
    low, high = [math.inf]*3, [-math.inf]*3
    vertices, edges = {}, set()
    volume6 = 0.0
    for row in struct.iter_unpack("<12fH", memoryview(data)[84:]):
        require(all(map(math.isfinite, row[:12])), "STL 含非有限数值")
        a, b, c = row[3:6], row[6:9], row[9:12]
        ids = []
        for p in (a, b, c):
            ids.append(vertices.setdefault(p, len(vertices)))
            for i in range(3):
                if p[i] < low[i]:
                    low[i] = p[i]
                if p[i] > high[i]:
                    high[i] = p[i]
        x, y, z = (b[i] - a[i] for i in range(3))
        u, v, w = (c[i] - a[i] for i in range(3))
        cross = (y*w-z*v, z*u-x*w, x*v-y*u)
        require(any(cross), "STL 有零面积三角形")
        volume6 += sum(a[i]*cross[i] for i in range(3))
        for i in range(3):
            edge = ids[i-1], ids[i]
            require(edge not in edges, "STL 共边重叠或朝向不一致")
            edges.add(edge)
    require(all((b, a) in edges for a, b in edges), "STL 存在未闭合边")
    require(volume6 > 0, "STL 有向总体积非正")
    return count, [round(b-a, 3) for a, b in zip(low, high)], round(volume6/6, 2)


FORMATS = {".jpg":"JPEG", ".jpeg":"JPEG", ".png":"PNG", ".webp":"WEBP",
           ".bmp":"BMP", ".tif":"TIFF", ".tiff":"TIFF"}
EXTENSIONS = set(FORMATS) | {".obj", ".stl"}
PHOTO_KEYS = {"width", "height", "aspect_ratio"}
MODEL_KEYS = {"size_mm", "tolerance_mm", "unit"}
JSON_RULES = {
    "sokoban": {"kind", "level_count"},
    "time_billing": {"kind", "block_minutes", "block_price", "minimum_minutes",
                     "night_start", "night_end", "night_multiplier"},
}


def issue(code, expected, actual, action, level="review"):
    return dict(code=code, expected=expected, actual=actual, next=action, level=level)


def outcome(summary, details, issues):
    status = next((s for s in ("fail","unsupported","review") if any(
        i["level"] == s for i in issues)), "pass")
    details["technical_pass"] = status == "pass"
    if status == "pass":
        status = "review"
        if details.get("decoded"):
            issues.append(issue("visual_acceptance", "画面内容和用途符合要求", "指定技术项一致，尚未对照画面",
                                "对照原图查看主体、边缘、文字和色彩，再确认交付版本。"))
        else:
            issues.append(issue("model_acceptance", "外观、方向与装配满足用途", "指定技术项一致，尚未验证实物配合",
                                "在建模软件中对照尺寸图和各视图，打印件还需核对切片、间隙和试装结果。"))
    return dict(status=status, summary=summary, details=details, issues=issues)


class NotCovered(Exception):
    pass


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError("需要正数")
    return float(value)


def ratio(value):
    if isinstance(value, str) and ":" in value:
        a,b = value.split(":")
        return number(float(a.strip())) / number(float(b.strip()))
    return number(value)


def decode(path):
    from PIL import Image, ImageOps
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(path.data), formats=list(set(FORMATS.values()))) as img:
            if img.format != FORMATS.get(path.suffix.lower()):
                raise ValueError("文件格式与扩展名不符")
            if img.width * img.height > 16_000_000:
                raise NotCovered("图片超过 1600 万像素")
            if getattr(img, "n_frames", 1) != 1:
                raise NotCovered("需要逐帧或逐页验收")
            img.verify()
        with Image.open(io.BytesIO(path.data), formats=list(set(FORMATS.values()))) as img:
            img.load()
            orientation = img.getexif().get(274, 1)
            if not isinstance(orientation, int) or orientation not in range(1, 9):
                raise ValueError("EXIF 方向值无效")
            ImageOps.exif_transpose(img, in_place=True)
            return img.convert("RGBA"), orientation


def image_warnings(img, details, issues):
    from PIL import Image, ImageFilter, ImageStat
    # Neutral background avoids counting transparent pixels as clipped shadows.
    sample = img.copy()
    sample.thumbnail((1024, 1024))
    if sample.getchannel("A").getbbox() is None:
        issues.append(issue("transparent", "存在可见画面", "图像完全透明",
                            "回到源工程检查图层可见性和透明度，再另存预览。"))
        return
    grey = Image.new("L", sample.size, 128)
    grey.paste(sample.convert("L"), mask=sample.getchannel("A"))
    h = grey.histogram()
    for key, label, count in (("dark","接近纯黑",sum(h[:9])), ("bright","接近纯白",sum(h[247:]))):
        fraction = count / sum(h)
        details[key + "_fraction"] = round(fraction, 4)
        if fraction >= 0.9:
            issues.append(issue(key, "检查亮暗部细节", f"{fraction:.1%} 的预览像素{label}",
                                "对照原图查看直方图和主体细节。确认是有意的高调或低调画面后再放行。"))
            return
    if min(grey.size) >= 32:
        edges = grey.filter(ImageFilter.Kernel((3,3), (0,1,0,1,-4,1,0,1,0), 1, 128))
        score = ImageStat.Stat(edges.crop((1,1,grey.width-1,grey.height-1))).var[0]
        details["edge_variance"] = round(score, 2)
        if score < 12:
            issues.append(issue("soft", "主体清晰或有意虚化", "预览边缘变化很少，可能模糊或本来就没有纹理",
                                "按原尺寸查看对焦位置和文字边缘，再对照源文件确认。"))


def photo(path, rules):
    try:
        from PIL import Image
    except ImportError as error:
        raise NotCovered("缺少 Pillow，请改用已装 Pillow 10.1 或更新版的 Python 环境") from error
    try:
        img, orientation = decode(path)
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as error:
        raise NotCovered("图片超出轻量解码范围") from error
    w,h = img.size
    details = dict(width=w, height=h, exif_orientation=orientation, decoded=True)
    issues = []
    for key, label, value in (("width","宽度",w), ("height","高度",h)):
        if key in rules:
            target = rules[key]
            if type(target) is not int or target <= 0:
                issues.append(issue("rule", f"{label}为正整数像素", "规则无效", f"把 {key} 写成像素数后重试。"))
            elif value != target:
                issues.append(issue(key, f"{label} {target} 像素", f"{value} 像素",
                                    "按原图方向核对裁切与导出尺寸，保持比例重新导出新文件。", "fail"))
    if "aspect_ratio" in rules:
        try:
            target = number(ratio(rules["aspect_ratio"]))
        except (ValueError, TypeError, OverflowError):
            issues.append(issue("rule", "有效宽高比", "比例规则无效", "用正数或 3:2 这样的宽高比填写 aspect_ratio。"))
        else:
            if not math.isclose(w/h, target, rel_tol=1e-6):
                issues.append(issue("aspect", f"宽高比 {rules['aspect_ratio']}", f"{w}:{h}",
                                    "检查旋转方向与构图，按指定比例裁切后重新导出，不要拉伸。", "fail"))
    image_warnings(img, details, issues)
    if not ({"width","height","aspect_ratio"} & rules.keys()):
        issues.append(issue("intent", "明确照片验收条件", "已解码，尚未指定目标尺寸或比例",
                            "对照原图核对主体、色彩和裁切，补充目标宽高或宽高比再验。"))
    if rules.keys() - PHOTO_KEYS:
        issues.append(issue("unknown_rule","仅使用已支持的图片验收条件","有字段未被检查",
                            "核对规则字段名，其他要求请单独复核。"))
    return outcome(f"图片已解码 · 方向归一后 {w}×{h} 像素，画面内容仍需目视", details, issues)


def stl(path):
    if len(path.data) > 5_000_084:
        raise NotCovered("STL 超出单件 10 万面上限")
    data = path.data
    if data.lstrip().startswith(b"solid") and b"facet normal" in data[:512]:
        raise NotCovered("当前只支持二进制 STL，请另存为二进制 STL")
    count, _, volume = mesh(data)
    # The existing mesh report rounds its spans. Keep raw coordinates for tolerance checks.
    low, high = [math.inf]*3, [-math.inf]*3
    for face in struct.iter_unpack("<12x9f2x", memoryview(data)[84:]):
        for i in range(3):
            low[i] = min(low[i], *face[i::3])
            high[i] = max(high[i], *face[i::3])
    return [b-a for a,b in zip(low,high)], dict(faces=count, signed_volume_rounded=volume, paired_edges=True)


def obj(path, issues):
    if len(path.data) > 8_000_000:
        raise NotCovered("OBJ 超出轻量检查范围")
    points, used, edges = [], set(), set()
    counts = [0,0,0]
    faces = 0
    with io.TextIOWrapper(io.BytesIO(path.data), encoding="utf-8-sig") as fp:
        for line_no, line in enumerate(fp, 1):
            if len(line) > 16384:
                raise NotCovered("OBJ 单行超过限制")
            fields = line.split("#",1)[0].split()
            if not fields:
                continue
            tag, *args = fields
            if tag in ("v", "vt", "vn"):
                slot = ("v","vt","vn").index(tag)
                if len(args) not in ((3,6),(1,2,3),(3,))[slot]:
                    raise NotCovered(f"第 {line_no} 行的 OBJ 坐标格式需要建模软件检查")
                values = tuple(map(float,args))
                if not all(math.isfinite(n) for n in values):
                    raise ValueError(f"第 {line_no} 行有无效坐标")
                if tag == "v":
                    points.append(values[:3])
                counts[slot] += 1
            elif tag == "f":
                ids = []
                for reference in args:
                    indices = reference.split("/")
                    if len(indices) > 3 or not indices[0] or not indices[-1]:
                        raise ValueError(f"第 {line_no} 行的面索引格式错误")
                    for slot, raw in enumerate(indices):
                        if raw:
                            i = int(raw)
                            resolved = i-1 if i>0 else counts[slot]+i
                            if not 0 <= resolved < counts[slot]:
                                raise ValueError(f"第 {line_no} 行的面索引越界")
                            if slot == 0:
                                ids.append(resolved)
                if len(ids) < 3 or len(set(ids)) != len(ids):
                    raise ValueError(f"第 {line_no} 行的面顶点不足或重复")
                a = points[ids[0]]
                b = points[ids[1]]
                x,y,z = (b[i]-a[i] for i in range(3))
                for index in ids[2:]:
                    u,v,w = (points[index][i]-a[i] for i in range(3))
                    if any((y*w-z*v, z*u-x*w, x*v-y*u)):
                        break
                else:
                    raise ValueError(f"第 {line_no} 行的面面积为零")
                for i, current in enumerate(ids):
                    edge = ids[i-1], current
                    if edge in edges:
                        raise NotCovered(f"第 {line_no} 行存在重复有向边，请回建模软件检查重叠面与法线")
                    edges.add(edge)
                used.update(ids)
                faces += 1
            elif tag not in ("g","s","o","mtllib","usemtl"):
                raise NotCovered(f"第 {line_no} 行含未支持的 OBJ 指令，请另导出多边形网格")
            if len(points) > 100_000 or len(edges) > 300_000:
                raise NotCovered("OBJ 顶点或共边数量超出限制")
    if not faces:
        raise ValueError("OBJ 缺少可检查的多边形面")
    closed = all((v,u) in edges for u,v in edges)
    if not closed:
        issues.append(issue("open_edges","核对模型用途","OBJ 存在开放边，可能是有意的曲面",
                            "若需打印实体，请在建模软件中定位开放边、封口并核对法线。"))
    spans = [max(points[i][j] for i in used)-min(points[i][j] for i in used) for j in range(3)]
    return spans, dict(faces=faces, vertices=len(points), paired_edges=closed)


def model(path,rules):
    issues = []
    spans, details = stl(path) if path.suffix.lower()==".stl" else obj(path, issues)
    details["spans"] = spans
    if not all(math.isfinite(x) for x in spans):
        raise ValueError("模型范围无效")
    unit = rules.get("unit")
    scale = {"mm":1, "cm":10, "m":1000, "in":25.4}.get(str(unit).lower())
    if not scale:
        issues.append(issue("unit", "源文件坐标单位", "模型格式没有可靠的物理单位声明",
                            "核对建模软件的导出单位，将 unit 设为 mm、cm、m 或 in 后再检查。"))
    else:
        mm = [s*scale for s in spans]
        if not all(math.isfinite(x) for x in mm):
            raise ValueError("换算后的模型范围无效")
        details.update(unit=unit, size_mm=mm)
    if "tolerance_mm" not in rules:
        issues.append(issue("tolerance", "明确的单轴公差", "尚未指定 tolerance_mm，未判定尺寸合格",
                            "按使用要求填写允许偏差的毫米数，再复核三轴尺寸。"))
    if "size_mm" not in rules:
        issues.append(issue("intent", "目标 XYZ 外形尺寸", "尚未指定目标尺寸",
                            "核对方向与实际用途，给出 size_mm 的 X、Y、Z 三个毫米值和 tolerance_mm。"))
    else:
        try:
            sizes = rules["size_mm"]
            if not isinstance(sizes,(tuple,list)) or len(sizes)!=3:
                raise ValueError
            sizes = [number(s) for s in sizes]
            tol = rules.get("tolerance_mm")
            if "tolerance_mm" in rules and (type(tol) not in (int,float) or not math.isfinite(tol) or tol < 0):
                raise ValueError
        except (ValueError, OverflowError):
            issues.append(issue("rule","三项正尺寸与非负公差","尺寸规则不完整",
                                "按毫米填写 size_mm，例如 [40,30,20]，并填写非负的 tolerance_mm。"))
        else:
            if scale and tol is not None:
                details["tolerance_mm"] = tol
                for axis,expected,actual in zip("XYZ", sizes, mm):
                    if abs(actual - expected) > tol + 1e-10:
                        issues.append(issue("size_" + axis, f"{axis} 轴 {expected:g} ± {tol:g} 毫米",
                                            f"{actual:.9g} 毫米",
                                            f"核对导出单位和旋转方向，再复核 {axis} 轴参数，修正后另导出副本。", "fail"))
    extent = " × ".join(f"{v:.7g}" for v in details.get("size_mm", spans))
    if rules.keys() - MODEL_KEYS:
        issues.append(issue("unknown_rule","仅使用已支持的模型验收条件","有字段未被检查",
                            "核对规则字段名，其他要求请单独复核。"))
    return outcome(f"{details['faces']} 面 · XYZ {extent} {'毫米' if scale else '坐标单位'}，未验实物配合",
                   details, issues)


OFFICE = {"docx": ("word/document.xml", "document"),
          "xlsx": ("xl/workbook.xml", "workbook"),
          "pptx": ("ppt/presentation.xml", "presentation")}


class Unavailable(Exception):
    pass


class Invalid(Exception):
    pass


REL = ("http://schemas.openxmlformats.org/officeDocument/2006/relationships",
       "http://purl.oclc.org/ooxml/officeDocument/relationships")
SHEET_ROOTS = {"worksheet": "worksheet", "chartsheet": "chartsheet", "dialogsheet": "dialogsheet",
               "xlMacrosheet": "macrosheet", "xlIntlMacrosheet": "macrosheet"}


def read_part(z, counts, name, expected, label, stream=False):
    if counts[name] != 1:
        raise Invalid(label + "缺失或重复")
    try:
        with safe_xml(z, name) as f:
            if stream:
                # Sheet XML may hold millions of cells. Retain no cell contents.
                for _, root in ET.iterparse(f, events=("end",)):
                    root.clear()
            else:
                root = ET.parse(f).getroot()
    except ET.ParseError:
        raise Invalid(label + " XML 损坏")
    if root.tag.split("}")[-1] != expected:
        raise Invalid(label + "根元素不匹配")
    return root


def target_name(link, base, counts):
    target = urlsplit(link.get("Target", ""))
    if (link.get("TargetMode", "Internal") != "Internal" or target.scheme or target.netloc
            or not target.path or target.query or target.fragment):
        raise Invalid("文档主内容关系未指向包内文件")
    name = posixpath.normpath(posixpath.join(base, target.path)).lstrip("/")
    return name if counts[name] else unquote(name)


def check_pages(z, counts, ext, core, main):
    xlsx = ext == "xlsx"
    group, item, label = ("sheets", "sheet", "工作表") if xlsx else ("sldIdLst", "sldId", "幻灯片")
    entries = main.findall(f"./{{*}}{group}/{{*}}{item}")
    if not entries:
        if xlsx:
            raise Invalid("工作簿未列出工作表")
        # A newly created presentation may legitimately have zero slides.
        raise Unavailable("演示文稿没有列出幻灯片，未验证页面")
    base, filename = posixpath.split(core)
    rels = read_part(z, counts, f"{base}/_rels/{filename}.rels", "Relationships", label + "关系文件")
    by_id = {}
    for link in rels.findall("{*}Relationship"):
        rid = link.get("Id")
        if not rid or rid in by_id:
            raise Invalid(label + "关系编号缺失或重复")
        by_id[rid] = link
    if len(entries) > 1024:
        raise Unavailable("文档页数超过限制")
    visited = set()
    for i, entry in enumerate(entries, 1):
        part = f"第 {i} 张{label}"
        refs = [entry.get(f"{{{ns}}}id") for ns in REL if entry.get(f"{{{ns}}}id")]
        if len(refs) != 1 or refs[0] not in by_id:
            raise Invalid(part + "的关系不存在或不唯一")
        link = by_id[refs[0]]
        kind = link.get("Type", "").rsplit("/", 1)[-1]
        expected = SHEET_ROOTS.get(kind) if xlsx else ("sld" if kind == "slide" else None)
        if not expected:
            raise Invalid(part + "的关系类型错误")
        target = target_name(link, base, counts)
        if target in visited:
            raise Invalid(part + "重复指向同一页")
        visited.add(target)
        read_part(z, counts, target, expected, part, stream=True)
    return f"{len(entries)} 张{label}关系和 XML"


PHOTO_RULES = {"width": 640, "height": 480, "aspect_ratio": "4:3"}
BOX_RULES = {"size_mm": [40, 30, 20], "unit": "mm", "tolerance_mm": 0.05}


def write_photo(path, size=(640, 480)):
    """Generate a deterministic high-contrast test chart, not a user photograph."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", size, "#9caec8")
    draw = ImageDraw.Draw(img)
    for y in range(0, size[1], 24):
        for x in range(0, size[0], 24):
            draw.rectangle((x, y, x+17, y+17), fill="#1e2335" if ((x+y)//24)%2 else "#f3d8b8")
    draw.line([(0, 0), size], fill="#da5044", width=5)
    img.save(path)
    return Path(path)


def write_box(path, size=(40, 30, 20)):
    x, y, z = size
    points = [(0,0,0), (x,0,0), (x,y,0), (0,y,0), (0,0,z), (x,0,z), (x,y,z), (0,y,z)]
    faces = [(0,3,2,1), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)]
    with Path(path).open("wb") as output:
        output.write(struct.pack("<80sI", b"Box", 12))
        for a, b, c, d in faces:
            for u, v, w in [(a,b,c), (a,c,d)]:
                output.write(struct.pack("<12fH", 0,0,0, *points[u], *points[v], *points[w], 0))
    return Path(path)


PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"


def fixture(path, ext, broken=False, *, strict=False, absolute=False, chart=False,
            xml_error=False, bad_id=False, bad_type=False, external=False, wrong_root=False):
    xlsx = ext == "xlsx"
    parent = "xl" if xlsx else "ppt"
    main = "workbook" if xlsx else "presentation"
    fmt = "spreadsheetml" if xlsx else "presentationml"
    kind = ("chartsheet" if chart else "worksheet") if xlsx else "slide"
    group = "sheets" if xlsx else "sldIdLst"
    page = "sheet" if xlsx else "sldId"
    root = kind if xlsx else "sld"
    ns = f"http://schemas.openxmlformats.org/{fmt}/2006/main"
    rel = REL[0]
    if strict:
        ns = "http://purl.oclc.org/ooxml/" + fmt + "/main"
        rel = "http://purl.oclc.org/ooxml/officeDocument/relationships"
    base = f"{parent}/{main}.xml"
    attrs = lambda i: f'name="Sheet{i}" sheetId="{i}"' if xlsx else f'id="{255+i}"'
    content = "application/vnd.openxmlformats-officedocument." + fmt
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as z:
        overrides = f'<Override PartName="/{base}" ContentType="{content}.main+xml"/>'
        links = entries = ""
        for i in (1, 2):
            link = f"{kind}s/{page}{i}.xml"
            mode = ' TargetMode="External"' if external and i == 2 else ""
            target = f"/{parent}/{link}" if absolute else link
            rtype = "image" if bad_type and i == 2 else kind
            links += f'<Relationship Id="rId{i}" Type="{rel}/{rtype}" Target="{target}"{mode}/>'
            ref = 42 if bad_id and i == 2 else i
            entries += f'<{page} {attrs(i)} r:id="rId{ref}"/>'
            overrides += f'<Override PartName="/{parent}/{link}" ContentType="{content}.{kind}+xml"/>'
            if i == 2 and broken:
                continue
            tag = "unexpected" if wrong_root and i == 2 else root
            body = "<sheetData/>" if xlsx and not chart else "<cSld><spTree/></cSld>"
            xml = f'<{tag} xmlns="{ns}">{body}</{tag}>'
            z.writestr(f"{parent}/{link}", xml[:-1] if xml_error and i == 2 else xml)
        z.writestr("[Content_Types].xml", f'<Types xmlns="{TYPES}">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   f'<Default Extension="xml" ContentType="application/xml"/>{overrides}</Types>')
        z.writestr("_rels/.rels", f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{rel}/officeDocument" Target="{base}"/></Relationships>')
        z.writestr(base, f'<{main} xmlns="{ns}" xmlns:r="{rel}"><{group}>{entries}</{group}></{main}>')
        z.writestr(f"{parent}/_rels/{main}.xml.rels", f'<Relationships xmlns="{PKG}">{links}</Relationships>')


MAX_BYTES = 16 * 1024**2
EXITS = {"pass": 0, "fail": 1, "unsupported": 2, "review": 4}
LABELS = {"pass": "指定检查通过", "fail": "发现问题", "unsupported": "未覆盖", "review": "仍需人工复核"}


@dataclass(frozen=True)
class Sample:
    suffix: str
    data: bytes


def capabilities():
    return dict(version="0.5.1-rc.4", edition="portable",
                formats=sorted(EXTENSIONS | {".json", ".jsonl", ".ndjson", ".py", ".zip", ".docx", ".xlsx", ".pptx"}),
                pillow=importlib.util.find_spec("PIL") is not None,
                condition_fields=dict(photo=sorted(PHOTO_KEYS), model=sorted(MODEL_KEYS),
                                      **{name: sorted(fields) for name, fields in JSON_RULES.items()}),
                json_checks=dict(
                    sokoban="自动识别标准推箱子关卡并逐关求解。可指定 kind=sokoban 和原要求的 level_count。",
                    time_billing="计费结果单请显式指定 kind=time_billing 及用户给定的所有计费条件。",
                    other="其他 JSON 只检查格式，未校验业务逻辑。"),
                status=LABELS, max_files=8, max_bytes=MAX_BYTES,
                scope="仅检查文件结构或指定技术条件。照片内容、装配、文档排版与程序行为须单独验证。")


def safe_xml(z, name):
    if z.getinfo(name).file_size > 4 * 1024**2:
        raise Unavailable("单个 XML 超过限制")
    data = z.read(name)
    if b"\x00" in data or b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise Unavailable("仅检查不含文档类型定义的常规 XML")
    return io.BytesIO(data)


def archive(sample):
    ext = sample.suffix[1:]
    with zipfile.ZipFile(io.BytesIO(sample.data)) as z:
        members = z.infolist()
        if len(members) > 2048 or sum(m.file_size for m in members) > 64 * 1024**2:
            raise Unavailable("压缩包的文件数或解包大小超过限制")
        if any(m.flag_bits & 1 or m.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
               for m in members):
            raise Unavailable("只支持未加密的普通 ZIP 或 Deflate 压缩")
        if z.testzip() is not None:
            raise Invalid("ZIP 成员校验失败")
        if ext == "zip":
            return "ZIP 结构和成员 CRC"
        counts = Counter(z.namelist())
        _, root = OFFICE[ext]
        read_part(z, counts, "[Content_Types].xml", "Types", "文档类型声明")
        rels = read_part(z, counts, "_rels/.rels", "Relationships", "文档关系文件")
        docs = [link for link in rels.findall("{*}Relationship")
                if link.get("Type", "").endswith("/officeDocument")]
        if len(docs) != 1:
            raise Invalid("主文档关系缺失或不唯一")
        core = target_name(docs[0], "", counts)
        main = read_part(z, counts, core, root, "主文档")
        result = ext + " 成员 CRC 和主文档结构"
        if ext in ("xlsx", "pptx"):
            result += "、" + check_pages(z, counts, ext, core, main)
        return result


def reject_constant(_):
    raise Invalid("JSON 包含非标准数值")


def generic(sample):
    if sample.suffix in (".docx", ".xlsx", ".pptx", ".zip"):
        return archive(sample)
    if len(sample.data) > 2 * 1024**2:
        raise Unavailable("源文件或 JSON 超过 2 MiB")
    text = sample.data.decode("utf-8-sig")
    if sample.suffix == ".py":
        ast.parse(text)
        return "Python 语法树可解析，未运行源码"
    if not text:
        raise Invalid("没有 JSON 记录")
    for line in io.StringIO(text):
        json.loads(line, parse_constant=reject_constant)
    return sample.suffix[1:] + " 格式可解析"


def snapshot(fd, suffix):
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_BYTES:
        raise Unavailable("只检查不超过 16 MiB 的常规单链接文件")
    with os.fdopen(os.dup(fd), "rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    end = os.fstat(fd)
    if (len(data) != info.st_size or end.st_size != info.st_size or
        end.st_mtime_ns != info.st_mtime_ns or end.st_ctime_ns != info.st_ctime_ns):
        raise Unavailable("检查途中输入变化，保存后重试")
    return Sample(suffix, data)


def local_file(raw, scope):
    p = Path(raw)
    if not p.name or p.suffix.lower() not in capabilities()["formats"]:
        raise Unavailable("不支持该文件类型")
    if scope is None:
        if p.is_symlink() or not p.is_file():
            raise Unavailable("需要已下载的常规文件")
        fd = os.open(p, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) |
                     getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    else:
        root, anchor = scope
        if p.is_absolute():
            if not p.is_relative_to(root):
                raise Unavailable("文件不在授权目录中")
            p = p.relative_to(root)
        if not p.parts or len(p.parts) > 32 or not all(map(access.name_ok, p.parts)):
            raise Unavailable("不允许该路径")
        # Each component is opened relative to its pinned parent, with no symlink traversal.
        fd = os.dup(anchor)
        try:
            for i, part in enumerate(p.parts):
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                if i < len(p.parts) - 1:
                    flags |= os.O_DIRECTORY
                else:
                    info = os.stat(part, dir_fd=fd, follow_symlinks=False)
                    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
                            or info.st_size > MAX_BYTES or getattr(info, "st_flags", 0) & 0x40000000):
                        raise Unavailable("只检查本地单链接普通文件")
                nxt = os.open(part, flags, dir_fd=fd)
                os.close(fd)
                fd = nxt
        except BaseException:
            os.close(fd)
            raise
    try:
        if scope is not None and not os.path.samestat(info, os.fstat(fd)):
            raise Unavailable("输入文件已变化")
        return snapshot(fd, p.suffix.lower())
    finally:
        os.close(fd)


def problem(status, message):
    return dict(status=status, summary=message, details={"technical_pass": False},
                issues=[dict(expected="可在检查范围内解析的输入", actual=message,
                             next="核对文件、权限和条件，保留原件，必要时另存副本复验。")])


def json_check(sample, rules):
    if len(sample.data) > 2 * 1024**2:
        raise Unavailable("JSON 超过 2 MiB")
    duplicate = False

    def pairs(rows):
        nonlocal duplicate
        obj = dict(rows)
        duplicate |= len(obj) != len(rows)
        return obj

    kind = rules.get("kind")
    data = json.loads(sample.data.decode("utf-8-sig"), parse_constant=reject_constant,
                      parse_float=Decimal if kind == "time_billing" else float, object_pairs_hook=pairs)
    if not rules or rules.keys() == {"level_count"}:
        if puzzle_check.recognizes(data):
            kind = "sokoban"
        elif not rules:
            return dict(status="pass", summary="json 格式可解析，未核对业务逻辑",
                        details={"technical_pass": True, "check": "json"}, issues=[])
    if not isinstance(kind, str) or kind not in JSON_RULES or rules.keys() - JSON_RULES[kind]:
        raise Unavailable("JSON 专项条件不受支持，请核对 kind 和字段")
    if duplicate:
        raise Unavailable("专项 JSON 含重复字段，无法唯一确定交付结果")
    module = puzzle_check if kind == "sokoban" else billing_check
    try:
        result = module.inspect_data(data, dict(rules))
        status = result["status"]
        issues = result["issues"]
        if (status not in LABELS or not isinstance(result["summary"], str)
                or not isinstance(result["details"], dict) or not isinstance(issues, list)
                or not all(isinstance(row, dict) and {"expected", "actual", "next"} <= row.keys()
                           for row in issues)):
            raise ValueError("invalid checker output")
        details = dict(result["details"], check=kind)
        details.setdefault("technical_pass", status == "pass")
        if status in ("fail", "unsupported"):
            details["technical_pass"] = False
        output = dict(status=status, summary=result["summary"], details=details, issues=issues)
        json.dumps(output, allow_nan=False)
        return output
    except Exception as exc:
        raise Unavailable("专项检查未能完成，不能作通过处理") from exc


def inspect(raw, rules, scope):
    try:
        suffix = Path(raw).suffix.lower()
        keys = PHOTO_KEYS if suffix in FORMATS else MODEL_KEYS if suffix in (".obj", ".stl") else set()
        if suffix != ".json" and rules.keys() - keys:
            raise Unavailable("条件字段不受支持，请核对格式和字段")
        sample = local_file(raw, scope)
        if suffix == ".json":
            return json_check(sample, rules)
        if suffix in FORMATS:
            return photo(sample, rules)
        if suffix in (".obj", ".stl"):
            return model(sample, rules)
        return dict(status="pass", summary=generic(sample), details={"technical_pass": True}, issues=[])
    except (Unavailable, NotCovered) as error:
        return problem("unsupported", str(error))
    except (Invalid, Rejected) as error:
        return problem("fail", str(error))
    except (FileNotFoundError, NotADirectoryError, PermissionError, IsADirectoryError):
        return problem("unsupported", "本地文件不可用或路径未获授权")
    except OSError as error:
        return problem("unsupported" if error.errno else "fail", "无法读取或解码本地文件")
    except Exception as error:
        return problem("fail", "文件解析失败 · " + type(error).__name__)


def run(paths, rules=None, scope=None):
    rules = {} if rules is None else rules
    try:
        valid = (isinstance(paths, list) and 1 <= len(paths) <= 8
                 and all(isinstance(x, str) and 0 < len(x) <= 4096 and "\x00" not in x for x in paths)
                 and isinstance(rules, dict) and (not rules or len(paths) == 1)
                 and len(json.dumps(rules, allow_nan=False)) <= 2048)
    except (ValueError, TypeError, RecursionError):
        valid = False
    if not valid:
        return dict(status="unsupported", summary="请传 1 到 8 个文件，指定条件时逐个提交有效 JSON 对象。", items=[])
    items = []
    for raw in paths:
        item = inspect(raw, rules, scope)
        name = Path(raw).name if scope is None or item["status"] != "unsupported" else "未受理文件"
        items.append(dict(name=name, **item))
    state = next((k for k in ("fail", "unsupported", "review") if any(i["status"] == k for i in items)), "pass")
    return dict(status=state, summary=LABELS[state], items=items)


def display(result):
    if not result["items"]:
        print(result["summary"])
    for row in result["items"]:
        print(f'{LABELS[row["status"]]}  {row["name"]}  {row["summary"]}')
        for issue in row["issues"]:
            if issue["actual"] != row["summary"]:
                print(f'  要求 {issue["expected"]}，实际 {issue["actual"]}。{issue["next"]}')


def demo():
    total = 0
    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        for broken in (True, False):
            print("问题样本" if broken else "修正样本")
            inputs = [(write_box(folder/"box.stl", (40, 30, 20.3 if broken else 20)), BOX_RULES)]
            if capabilities()["pillow"]:
                inputs.append((write_photo(folder/"photo.jpg", (640, 400 if broken else 480)), PHOTO_RULES))
            for ext in ("xlsx", "pptx"):
                path = folder / ("sample." + ext)
                fixture(path, ext, broken)
                inputs.append((path, {}))
            data = folder / "data.json"
            data.write_bytes(b'{"count":' if broken else b'{"count": 2}')
            inputs.append((data, {}))
            for file, rules in inputs:
                result = run([str(file)], rules)
                display(result)
                expected = "fail" if broken else ("review" if rules else "pass")
                if result["status"] != expected or (not broken and not result["items"][0]["details"]["technical_pass"]):
                    print("演示结果与预期不一致")
                    return 1
                total += 1
        if not capabilities()["pillow"]:
            print("未安装 Pillow，已跳过 JPG 样例。")
    print(f"完成 {total} 个合成样本检查，结果符合预期。照片与模型仍需人工复核。")
    return 0


def authorized_run(paths, rules, root, anchor, current):
    if len(paths) != 1:
        return dict(status="unsupported", summary="每次只检查一份获准成品", items=[])
    if current():
        result = run(paths, rules, scope=(root, anchor))
        if current():
            return result
    return dict(status="unsupported", summary="目录或授权已变化，旧连接停止受理", items=[])


def serve(root, anchor, current):
    if os.open not in os.supports_dir_fd or not hasattr(os, "O_NOFOLLOW"):
        print("本系统不支持受限目录访问，请用 check 单独检查。", file=sys.stderr)
        return 2
    try:
        from mcp.server.fastmcp import FastMCP
        from mcp.server.fastmcp.server import Settings
        from mcp.types import ToolAnnotations
    except ImportError:
        print("缺少兼容的 mcp 包，请在独立环境使用 mcp==1.30.0。", file=sys.stderr)
        return 2
    # Do not pick up a .env from the launching client's working directory.
    Settings.model_config["env_file"] = None
    server = FastMCP("CodeVerify", log_level="ERROR")
    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)

    @server.tool(annotations=hints)
    def verify_capabilities() -> dict[str, Any]:
        """列出支持的文件、条件和验收范围。"""
        return dict(capabilities(), max_files=1,
                    approved_scope=("inbox" if root == access.INBOX else "project") if current() else "inactive")

    @server.tool(annotations=hints)
    async def verify_check(paths: list[str], rules: dict | None = None) -> dict[str, Any]:
        """制作完成后、交付前，按用户原始要求只读验收已授权目录内的一份真实成品。直接传文件绝对路径或授权根内相对路径。图片用 width、height、aspect_ratio，模型用 unit、size_mm、tolerance_mm。推箱子关卡 JSON 自动逐关求解，或用 rules.kind=sokoban，可传 level_count。计费结果单 JSON 必须传 rules.kind=time_billing 以及原始 block_minutes、block_price、minimum_minutes、night_start、night_end、night_multiplier。普通 JSON 仅验格式。"""
        return authorized_run(paths, rules, root, anchor, current)

    server.run(transport="stdio")
    return 0


def main():
    if "FORMATS" not in globals():
        print("缺少完整的检查模块，请从发行包恢复 portable.py。", file=sys.stderr)
        return 2
    cli = argparse.ArgumentParser(description="本地文件复核，Python 3.11 或更高版本")
    sub = cli.add_subparsers(dest="action", required=True)
    checker = sub.add_parser("check", help="只读检查指定文件")
    checker.add_argument("paths", nargs="+")
    checker.add_argument("--rules", type=json.loads, default={})
    checker.add_argument("--json", action="store_true")
    sub.add_parser("demo", help="用临时文件运行离线演示")
    sub.add_parser("capabilities", help="查看支持范围")
    sub.add_parser("mcp", help="只读准备阶段已授权的一个根目录")
    args = cli.parse_args()
    if args.action == "demo":
        return demo()
    if args.action == "mcp":
        try:
            with access.approved() as scope:
                return serve(*scope)
        except (OSError, ValueError):
            print("未能核实授权目录，请从可信源码运行 prepare.py。", file=sys.stderr)
            return 2
    if args.action == "capabilities":
        print(json.dumps(capabilities(), ensure_ascii=False))
        return 0
    result = run(args.paths, args.rules)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    else:
        display(result)
    return EXITS[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
