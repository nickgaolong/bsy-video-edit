#!/usr/bin/env python3
"""Search and retrieve candidate stills or silent video. No local media is uploaded."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

UA = "BishengyunVideo/1.0 (interactive printing-industry image search; Python urllib)"
COMMONS = "https://commons.wikimedia.org/w/api.php?"
PEXELS = "https://api.pexels.com/v1/videos/"
CATEGORIES = {
    "Inkjet printers": "喷墨打印机|喷绘|喷绘机|写真机|大幅面打印|inkjet printer|large format printer",
    "Laser printers": "激光打印机|激光打印|laser printer",
    "Photocopiers": "复印|复印机|复印设备|photocopier|copier",
    "Printing presses": "印刷机|印刷设备|printing press|printing machine",
    "Print shops": "图文店|图文广告店|打印店|快印店|印刷厂|图文快印|print shop|printing shop",
    "Plotters": "绘图仪|绘图机|plotter",
    "Printers": "打印机|打印设备|打印|printer",
    "Offset printing": "胶印|胶印机",
    "Screen printing": "丝印|丝网印刷",
    "Printing": "印刷",
    "Sign making": "招牌|标识制作|广告牌制作",
    "Laminators": "覆膜机|过塑机|laminator",
    "Vinyl cutters": "刻字机|vinyl cutter",
    "Paper cutters": "裁纸机|切纸机|裁纸|paper cutter",
    "Bookbinding": "装订|装订机|胶装",
    "Business cards": "名片|business card",
    "Office work": "办公|员工办公",
    "Ink cartridges": "墨盒|ink cartridge",
    "Cash registers": "收银机|收银|cash register",
}
INDEX = {k.casefold(): cat for cat, words in CATEGORIES.items() for k in [cat, *words.split("|")]}
MIB = 1024 * 1024
TYPES = {"image/jpeg": "jpg", "image/png": "png", "video/mp4": "mp4"}
HOSTS = {
    "commons": {"upload.wikimedia.org"},
    "pexels": {"videos.pexels.com", "video-files.pexels.com", "player.vimeo.com",
               "vod-progressive.akamaized.net", "vod-progressive-ak.vimeocdn.com",
               "vod-progressive-fp.vimeocdn.com"},
}


def clean(value, size=300):
    plain = html.unescape(re.sub(r"<[^>]*>", " ", str(value or "")))
    return " ".join(re.sub(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", " ", plain).split())[:size]


def allowed(url, hosts):
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and parsed.netloc.lower() in hosts
            and not any(c.isspace() or c in "\\\x00" for c in url))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get(url, hosts, token=None, media=False):
    headers = {"User-Agent": UA}
    if token:
        if not url.startswith(PEXELS):
            raise ValueError("只可向 Pexels 官方接口发送认证。")
        if media or not re.fullmatch(r"[A-Za-z0-9._~-]{8,200}", token):
            raise ValueError("Pexels 认证配置无效。")
        headers["Authorization"] = token
    opener = build_opener(NoRedirect)
    for i in range(4):
        if not allowed(url, hosts):
            raise ValueError("源站或下载地址未通过白名单校验。")
        try:
            return opener.open(Request(url, headers=headers), timeout=22)
        except HTTPError as exc:
            if not media or i == 3 or exc.code not in (301, 302, 303, 307, 308):
                raise
            url = urljoin(url, exc.headers.get("Location", ""))
            exc.close()


def api(url, key=None):
    with get(url, {"api.pexels.com"} if key else {"commons.wikimedia.org"}, key) as r:
        data = r.read(8 * MIB + 1)
    if len(data) > 8 * MIB:
        raise ValueError("搜索结果过大，请缩小范围。")
    obj = json.loads(data)
    if "error" in obj:
        err = obj["error"]
        code = clean(err.get("code", "")) if isinstance(err, dict) else "service-error"
        raise ValueError("素材库返回错误 " + code + "，请稍后重试或改用本地素材。")
    return obj


def commons(**kwargs):
    params = dict(action="query", format="json", formatversion=2, prop="imageinfo",
                  iiprop="url|size|mime|extmetadata", iiextmetadatafilter="Artist|LicenseShortName|LicenseUrl|Restrictions|ImageDescription|Attribution|Credit",
                  **kwargs)
    pages = api(COMMONS + urlencode(params)).get("query", {}).get("pages", [])
    hits = []
    for page in sorted(pages, key=lambda x: x.get("index", 9999)):
        if not page.get("imageinfo") or "pageid" not in page:
            continue
        info = page["imageinfo"][0]
        meta = info.get("extmetadata", {})
        def field(k, n=500):
            return clean(meta.get(k, {}).get("value"), n)
        lic, artist, link = field("LicenseShortName"), field("Artist"), field("LicenseUrl")
        # No ND, NC, share-alike, unknown rights or flagged restrictions in the default pool.
        if field("Restrictions") or not artist or "no machine-readable" in artist.casefold():
            continue
        if lic == "CC0":
            link = "https://creativecommons.org/publicdomain/zero/1.0/"
        elif lic == "Public domain":
            link = info["descriptionurl"]  # PD basis must be checked on the specific page.
        elif re.fullmatch(r"CC BY (?:[1234]\.0|2\.5)", lic):
            link = link.replace("http://", "https://", 1)
            if (not allowed(link, {"creativecommons.org"}) or
                    urlsplit(link).path.rstrip("/") != "/licenses/by/" + lic.split()[-1]):
                continue
        else:
            continue
        if not allowed(info["url"], HOSTS["commons"]) or not allowed(info["descriptionurl"], {"commons.wikimedia.org"}):
            continue
        w, h = info["width"], info["height"]
        if not (info["mime"] in ("image/jpeg", "image/png") and 0 < info["size"] <= 32*MIB
                and w*h <= 60_000_000 and max(w, h) >= 720 and min(w, h) >= 360):
            continue
        hits.append(dict(id="commons-" + str(page["pageid"]), title=clean(page["title"].removeprefix("File:")),
                         description=field("ImageDescription", 260), author=artist, license=lic, license_url=link,
                         attribution=field("Attribution") or field("Credit"), url=info["descriptionurl"],
                         source="commons", width=w, height=h, mime=info["mime"], _download=info["url"]))
    return hits


def pexels(endpoint):
    print("视频来源 Pexels  https://www.pexels.com/", file=sys.stderr)
    key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not key:
        raise ValueError("未配置 PEXELS_API_KEY。可用默认 commons 搜索图片。")
    data = api(PEXELS + endpoint, key)
    hits = []
    for video in data.get("videos", [data]):
        if not allowed(video.get("url", ""), {"www.pexels.com", "pexels.com"}):
            continue
        variants = [f for f in video.get("video_files", [])
                    if f.get("file_type") == "video/mp4" and allowed(f.get("link", ""), HOSTS["pexels"])
                    and 480 <= min(f.get("width") or 0, f.get("height") or 0)
                    and max(f["width"], f["height"]) <= 2560 and (f.get("size") or 0) <= 100*MIB]
        if not variants or not video.get("user", {}).get("name"):
            continue
        best = min(variants, key=lambda f: abs(min(f["width"], f["height"]) - 1080))
        label = urlsplit(video["url"]).path.rstrip("/").split("/")[-1].replace("-", " ")
        hits.append(dict(id="pexels-" + str(video["id"]), source="pexels", author=clean(video["user"]["name"]),
                         url=video["url"], title=clean(label), width=best["width"], height=best["height"],
                         duration=video.get("duration"), license="Pexels License", license_url="https://www.pexels.com/license/",
                         mime="video/mp4", _download=best["link"]))
    return hits


def search(q, source, limit):
    if source == "pexels":
        return pexels("search?" + urlencode({"query": q, "per_page": limit}))
    category = INDEX.get(q.casefold())
    if not category and not q.casefold().startswith("category:"):
        try:
            rows = commons(generator="search", gsrsearch=q + " filetype:bitmap", gsrnamespace=6,
                           gsrlimit=min(40, max(16, 4*limit)))
            if rows:
                return rows
        except ValueError as exc:
            if "cirrussearch" not in str(exc):
                raise
            print("关键词服务繁忙，将查询同名分类。", file=sys.stderr)
    name = category or q.partition(":")[2].strip() or q
    print("Wikimedia Commons 分类", name, file=sys.stderr)
    return commons(generator="categorymembers", gcmtitle="Category:" + name[:1].upper() + name[1:],
                   gcmtype="file", gcmlimit=48)


def resolve(id_):
    m = re.fullmatch(r"(commons|pexels)-([1-9][0-9]{0,12})", id_)
    if not m:
        raise ValueError("请传入搜索结果中的素材 ID。")
    source, n = m.groups()
    # Re-query each ID. Never trust a local cache for URLs, author or licensing.
    rows = commons(pageids=n) if source == "commons" else pexels("videos/" + n)
    for row in rows:
        if row["id"] == id_:
            return row
    raise ValueError("该编号未找到可用素材，或来源、尺寸、授权信息不符合筛选要求。")


def write_json(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    Path(f.name).replace(path)


def fetch(folder, row):
    mime, origin = row["mime"], row.pop("_download")
    name = row["id"] + "." + TYPES[mime]
    final = folder / name
    manifest = folder / "manifest.json"
    if manifest.is_symlink() or final.is_symlink():
        raise ValueError("文件路径不能是符号链接。")
    records = json.loads(manifest.read_text(encoding="utf-8-sig")) if manifest.exists() else {"assets": []}
    if not isinstance(records.get("assets"), list):
        raise ValueError("现有来源清单格式错误。")
    previous = next((a for a in records["assets"] if a.get("id") == row["id"]), None)
    if final.exists():
        if (previous and final.stat().st_size <= 100*MIB
                and previous.get("sha256") == hashlib.sha256(final.read_bytes()).hexdigest()
                and all(row[k] == previous.get(k) for k in ("license", "url", "license_url", "author"))):
            return previous
        raise ValueError("同名文件存在，或授权信息有变化。请保留原件，在新项目重新核验。")
    limit = (100 if mime == "video/mp4" else 32)*MIB
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        part = Path(tmp) / name
        with get(origin, HOSTS[row["source"]], media=True) as r, part.open("xb") as out:
            size = int(r.headers.get("Content-Length") or 0)
            if r.headers.get_content_type() != mime or not 0 <= size <= limit:
                raise ValueError("文件类型不符或文件过大。")
            end = time.monotonic() + 90
            while chunk := r.read(128*1024):
                if time.monotonic() > end or out.tell() + len(chunk) > limit:
                    raise ValueError("下载超时或超出大小限制。")
                digest.update(chunk)
                out.write(chunk)
            if not out.tell() or (size and size != out.tell()):
                raise ValueError("下载不完整。")
        with part.open("rb") as f:
            head = f.read(12)
        valid = {"image/jpeg": head.startswith(b"\xff\xd8\xff"), "image/png": head.startswith(b"\x89PNG\r\n\x1a\n"),
                 "video/mp4": head[4:8] == b"ftyp"}
        if not valid[mime]:
            raise ValueError("媒体文件头不匹配。")
        probe = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f",
                                {"image/jpeg":"jpeg_pipe", "image/png":"png_pipe", "video/mp4":"mov"}[mime],
                                "-show_entries", "stream=codec_type,width,height", "-of", "json", str(part)],
                               capture_output=True, timeout=20)
        streams = json.loads(probe.stdout).get("streams", []) if probe.returncode == 0 else []
        if (len(streams) != 1 or streams[0].get("codec_type") != "video" or
            not 1 <= streams[0].get("width", 0)*streams[0].get("height", 0) <= 60_000_000):
            raise ValueError("只允许可识别图片和单视频流的无声视频。")
        credit = f"{row['title']} — {row['author']} · {row['source']} · {row['license']} · {row['url']}"
        if row["url"] != row["license_url"]:
            credit += " · " + row["license_url"]
        row.update(path="stock/" + name, review="pending", sha256=digest.hexdigest(),
                   retrieved_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   credit=credit)
        records["assets"] = [a for a in records["assets"] if a.get("id") != row["id"]] + [row]
        part.rename(final)
        write_json(manifest, records)
    return row


def main():
    p = argparse.ArgumentParser(description="按需检索和下载图片或无声镜头，默认只进入待审区。")
    commands = p.add_subparsers(dest="action", required=True)
    s = commands.add_parser("search")
    s.add_argument("project", type=Path)
    s.add_argument("query")
    s.add_argument("--source", choices=["commons", "pexels"], default="commons")
    s.add_argument("--limit", type=int, default=6)
    f = commands.add_parser("fetch")
    f.add_argument("project", type=Path)
    f.add_argument("ids", nargs="+")
    args = p.parse_args()
    folder = args.project.resolve() / "stock"
    if folder.resolve() != folder:
        p.error("stock 目录不能重定向到其他位置。")
    if args.action == "search":
        q = args.query.strip()
        if (not 1 <= args.limit <= 15 or not 1 <= len(q) <= 100 or
                not re.fullmatch(r"(?i)(?:category:)?[\w \-.,()（）]+", q) or re.search(r"\d{7}", q)):
            p.error("请用 1 至 100 字的通用检索词，--limit 为 1 至 15。")
        rows = search(q, args.source, args.limit)[:args.limit]
        for row in rows:
            row.pop("_download", None)
        data = {"query":q, "source":args.source, "assets":rows}
        folder.mkdir(parents=True, exist_ok=True)
        write_json(folder / "candidates.json", data)
        print(json.dumps(data, ensure_ascii=False, indent=2))
        if not rows:
            print("无合适素材。可换通用词、Commons 英文分类或使用实拍。", file=sys.stderr)
        return 0
    if len(args.ids) > 5:
        p.error("每次最多选择 5 条素材。")
    folder.mkdir(parents=True, exist_ok=True)
    for key in dict.fromkeys(args.ids):
        row = fetch(folder, resolve(key))
        print(row["path"], row["credit"])
    print("候选暂存完毕，使用前需核对授权、画面和用途。", file=sys.stderr)
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except HTTPError as exc:
        sys.exit(f"素材服务返回 HTTP {exc.code}。请确认服务可用性、配额和来源，稍后重试。")
    except (URLError, TimeoutError, subprocess.TimeoutExpired):
        sys.exit("访问超时或服务不可达，请使用本地素材或稍后重试。")
    except (UnicodeError, json.JSONDecodeError, KeyError, TypeError):
        sys.exit("素材服务或本地清单的数据格式异常，请核对来源。")
    except FileNotFoundError:
        sys.exit("找不到文件或 ffprobe。请检查项目路径与 FFmpeg 安装。")
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
