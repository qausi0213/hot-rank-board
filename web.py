"""多平台热榜本地网页服务.

启动：python main.py web（或 python web.py）
流程：先读本地缓存 output/hot_cache.json；缺数据的平台现场抓取；浏览器自动打开页面。
"""

from __future__ import annotations

import hashlib  # 封面缓存文件的文件名（url → 哈希）
import io  # 把下载到的图片字节交给 Pillow 处理
import json  # 缓存读写用 JSON
import os  # 系统默认方式打开 URL（Windows 的 os.startfile）
import socket  # 探测空闲端口
import subprocess  # 兜底：用 cmd 的 start 命令打开浏览器
import threading  # 延迟打开浏览器
import time  # 等待服务就绪
import webbrowser  # 打开浏览器
from concurrent.futures import ThreadPoolExecutor  # 并行抓取 9 个平台
from pathlib import Path
from urllib.parse import urlsplit  # 解析封面图 url 的域名

import requests  # 服务端代抓封面图（绕过豆瓣等站点的防盗链）
from flask import Flask, Response, abort, jsonify, render_template, request
from PIL import Image  # 把封面缩成缩略图，减小传输体积

from sources import HEADERS, SOURCES, fetch_source, now_text

BASE_DIR = Path(__file__).parent
OUT_DIR = BASE_DIR / "output"
CACHE_FILE = OUT_DIR / "hot_cache.json"  # 网页版自己的缓存文件（不覆盖原命令行版缓存）
HOST = "127.0.0.1"  # 只监听本机，别人无法从外网访问
DEFAULT_PORT = 8000

# ============ 封面图代理相关配置 ============
IMG_CACHE_DIR = OUT_DIR / "img_cache"  # 缩略图缓存目录（output 已在 .gitignore 里）
IMG_SIZE = (240, 180)  # 缩略图最大宽高（像素）
# 只代理这些站点的图片，避免 /api/img 被利用去请求任意地址
IMG_REFERERS = {
    "hdslb.com": "https://www.bilibili.com/",  # B站视频封面
    "doubanio.com": "https://movie.douban.com/",  # 豆瓣电影海报（不带 Referer 会 418）
    "music.126.net": "https://music.163.com/",  # 网易云音乐专辑封面
    "toutiaoimg.com": "https://www.toutiao.com/",  # 今日头条配图
    "kugou.com": "https://m.kugou.com/",  # 酷狗音乐专辑封面
}

app = Flask(__name__, template_folder=str(BASE_DIR / "templates"))


def load_cache() -> dict:
    """读取缓存；文件不存在或损坏时返回空缓存（不让页面崩溃）."""
    try:
        cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        if not isinstance(cache, dict):
            cache = {}
    except (OSError, ValueError):
        cache = {}
    cache.setdefault("updated_at", "")
    if not isinstance(cache.get("sources"), dict):
        cache["sources"] = {}
    return cache


def save_cache(cache: dict) -> None:
    """把缓存写回 output/hot_cache.json（自动建目录）."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def fetch_many(keys: list[str]) -> dict[str, tuple[bool, object]]:
    """并行抓取多个平台，返回 {key: (是否成功, 条目列表或错误信息)}."""
    results: dict[str, tuple[bool, object]] = {}
    with ThreadPoolExecutor(max_workers=max(1, len(keys))) as pool:
        futures = {key: pool.submit(fetch_source, key) for key in keys}
        for key, fut in futures.items():
            try:
                results[key] = (True, fut.result())
            except Exception as exc:  # 单源失败不影响其他源
                results[key] = (False, str(exc))
    return results


def _set_ok(cache: dict, key: str, items: list) -> None:
    """记录一次成功抓取：更新条目和抓取时间."""
    cache["sources"][key] = {"fetched_at": now_text(), "ok": True, "error": None, "items": items}


def _set_fail(cache: dict, key: str, error: object) -> None:
    """记录一次失败抓取：保留旧数据，标记失败原因."""
    old = cache["sources"].get(key) or {}
    cache["sources"][key] = {
        "fetched_at": old.get("fetched_at", ""),
        "ok": False,
        "error": str(error),
        "items": old.get("items") or [],
    }


def build_response(cache: dict) -> dict:
    """把缓存整理成前端需要的结构（按 SOURCES 注册顺序返回 9 个平台）."""
    sources = []
    for src in SOURCES:
        entry = cache["sources"].get(src["key"]) or {}
        sources.append(
            {
                "key": src["key"],
                "name": src["name"],
                "metric_label": src["metric_label"],
                "metric_kind": src["metric_kind"],
                "fetched_at": entry.get("fetched_at", ""),
                "ok": entry.get("ok", False),
                "error": entry.get("error"),
                "items": entry.get("items") or [],
            }
        )
    return {"updated_at": cache.get("updated_at", ""), "sources": sources}


@app.get("/")
def index():
    """首页：返回单页 HTML."""
    return render_template("index.html")


def _image_referer(host: str) -> str | None:
    """按图片域名找到对应的 Referer（不在白名单里返回 None）."""
    for suffix, referer in IMG_REFERERS.items():
        if host == suffix or host.endswith("." + suffix):
            return referer
    return None


@app.get("/api/img")
def api_img():
    """封面图代理：服务端带 Referer 抓图 → 缩成缩略图 → 缓存到 output/img_cache."""
    url = (request.args.get("url") or "").strip()
    host = urlsplit(url).hostname or ""
    referer = _image_referer(host) if url.startswith(("http://", "https://")) else None
    if referer is None:
        abort(400)  # 只允许白名单站点 + http(s)
    cache_path = IMG_CACHE_DIR / (hashlib.sha256(url.encode("utf-8")).hexdigest()[:24] + ".jpg")
    if not cache_path.exists():
        try:
            resp = requests.get(
                url,
                headers={"User-Agent": HEADERS["User-Agent"], "Referer": referer},
                timeout=10,
            )
            resp.raise_for_status()
            image = Image.open(io.BytesIO(resp.content)).convert("RGB")
            image.thumbnail(IMG_SIZE)  # 等比缩小，不放大
            IMG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            image.save(cache_path, "JPEG", quality=82)
        except Exception:
            abort(404)  # 图片抓不到就返回 404，前端会隐藏这张图
    return Response(
        cache_path.read_bytes(),
        mimetype="image/jpeg",
        headers={"Cache-Control": "max-age=86400"},
    )


@app.get("/api/data")
def api_data():
    """返回全部平台的榜单数据；缺数据的平台现场抓一次并写入缓存."""
    cache = load_cache()
    missing = [s["key"] for s in SOURCES if not (cache["sources"].get(s["key"]) or {}).get("items")]
    if missing:  # 有平台没缓存 → 现场抓（有缓存的平台不重复请求）
        for key, (ok, value) in fetch_many(missing).items():
            if ok:
                _set_ok(cache, key, value)  # type: ignore[arg-type]
            else:
                _set_fail(cache, key, value)
        cache["updated_at"] = now_text()
        save_cache(cache)
    return jsonify(build_response(cache))


@app.post("/api/refresh")
def api_refresh():
    """刷新：并行重抓 9 个平台；单源失败保留旧数据并记录错误."""
    cache = load_cache()
    results = fetch_many([s["key"] for s in SOURCES])
    for key, (ok, value) in results.items():
        if ok:
            _set_ok(cache, key, value)  # type: ignore[arg-type]
        else:
            _set_fail(cache, key, value)
    cache["updated_at"] = now_text()
    save_cache(cache)
    return jsonify(build_response(cache))


def find_port(start: int = DEFAULT_PORT, end: int = 8020) -> int:
    """从 start 开始找一个空闲端口（8000 被占用就顺延）."""
    for port in range(start, end):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((HOST, port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"{start}-{end - 1} 端口都被占用，请关闭占用端口的程序后重试")


def find_browser_exe() -> str | None:
    """找本机可用的 Edge / Chrome 程序路径（直接启动浏览器，不依赖系统 URL 关联）."""
    candidates = [  # 按常见安装位置依次找
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def open_browser_when_ready(url: str, port: int, timeout: float = 10.0) -> None:
    """等端口真正能连上后再打开看板（最多等 timeout 秒），多种打开方式兜底."""
    deadline = time.time() + timeout
    while time.time() < deadline:  # 轮询：服务启动需要一点时间，没就绪就继续等
        try:
            with socket.create_connection((HOST, port), timeout=0.5):
                break  # 能连上端口 → 服务已就绪
        except OSError:
            time.sleep(0.2)
    openers = []  # 打开的尝试列表，按可靠性从高到低排列
    browser = find_browser_exe()  # 方式 1：直接让 Edge / Chrome 开一个新窗口（不经过系统关联，最稳）
    if browser:
        openers.append(
            lambda: subprocess.Popen(
                [browser, "--new-window", url],
                stdout=subprocess.DEVNULL,  # 不占用当前窗口的输出
                stderr=subprocess.DEVNULL,
            )
        )
    openers += [  # 方式 2~4：系统默认方式兜底
        lambda: webbrowser.open_new_tab(url),  # Python 标准库 webbrowser
        lambda: os.startfile(url),  # Windows 系统默认打开方式（返回 None 视为成功）
        lambda: subprocess.Popen(["cmd", "/c", "start", "", url]),  # cmd start 兜底
    ]
    for opener in openers:
        try:
            result = opener()
            if result is not False:  # webbrowser 返回 False 表示失败，其余情况视为已打开
                return
        except Exception:
            continue  # 换下一种方式


def start_server() -> None:
    """找空闲端口 → 后台等待服务就绪再自动打开浏览器 → 启动 Flask 服务."""
    port = find_port()
    url = f"http://{HOST}:{port}"
    print(f"热榜看板已启动：{url}")
    print("浏览器会自动打开看板；不要关闭这个窗口（按 Ctrl+C 或直接关窗口可停止服务）")
    # 后台线程：等服务真正能访问后再打开浏览器，避免出现“无法连接”的空白页
    threading.Thread(
        target=open_browser_when_ready, args=(url, port), daemon=True
    ).start()
    app.run(host=HOST, port=port, debug=False, use_reloader=False, threaded=True)


if __name__ == "__main__":
    start_server()
