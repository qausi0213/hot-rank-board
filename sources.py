"""多平台热榜抓取与归一化模块.

负责从 9 个公开榜单接口抓取数据，并统一成同一种条目格式：
    {"rank": int, "title": str, "url": str, "metric_value": int|float, "subtitle": str,
     "cover": str, "desc": str}

每个平台两个部分：
    parse_xxx(raw)  纯函数，只把接口返回的 JSON 整理成统一格式（方便单元测试）
    fetch_raw_xxx() 发 HTTP 请求，拿到原始 JSON 交给 parse_xxx 解析
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import requests

import scraper  # B站热门直接复用原抓取模块的解析函数

# 统一的浏览器请求头，降低被反爬拦截的概率
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
}
TIMEOUT = 10  # 请求超时 10 秒，避免网络异常时卡死
MAX_ITEMS = 50  # 每个平台最多展示前 50 条（V2EX 官方接口只返回 10 条）


def now_text() -> str:
    """返回当前时间字符串，统一用作抓取时间戳."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _clean_text(text: Any) -> str:
    """把简介文本里的换行、制表符、连续空白压成单个空格."""
    return " ".join(str(text or "").split())


def make_item(
    rank: int,
    title: str,
    url: str,
    metric_value: int | float,
    subtitle: str = "",
    cover: str = "",
    desc: str = "",
) -> dict[str, Any]:
    """构造一条统一格式的榜单数据."""
    return {
        "rank": rank,  # 排名，从 1 开始
        "title": str(title).strip(),  # 标题去首尾空格
        "url": str(url),  # 原文/播放页链接
        "metric_value": metric_value,  # 热度指标数值（含义由所属平台的 metric_label 决定）
        "subtitle": str(subtitle).strip(),  # 附加信息（UP主、作者、歌手等）
        "cover": str(cover).strip(),  # 封面图片 URL（没有封面的平台为空字符串）
        "desc": _clean_text(desc),  # 内容简介（视频简介/电影信息/专辑名等）
    }


def _get_json(url: str, params: dict | None = None, headers: dict | None = None) -> Any:
    """发 GET 请求并返回解析后的 JSON（HTTP 状态异常会抛错）."""
    resp = requests.get(  # 第 1 步：发请求（合并通用请求头与额外请求头）
        url,
        params=params,
        headers={**HEADERS, **(headers or {})},
        timeout=TIMEOUT,
    )
    resp.raise_for_status()  # 第 2 步：HTTP 状态码异常直接抛错
    return resp.json()  # 第 3 步：解析 JSON 响应体


# ============ 1. B站热门 ============


def fetch_raw_bili_hot() -> Any:
    """请求 B站综合热门接口，返回原始 JSON."""
    return _get_json(
        scraper.API_URL,
        params={"ps": MAX_ITEMS, "pn": 1},
        headers={"Referer": "https://www.bilibili.com/"},
    )


def parse_bili_hot(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """解析 B站热门：取 data.list 前 50 条；封面=pic，简介=desc."""
    if raw.get("code") != 0:  # B站接口约定 code=0 才成功
        raise RuntimeError(f"B站热门接口返回错误 code={raw.get('code')}")
    videos = (raw.get("data") or {}).get("list") or []
    out: list[dict[str, Any]] = []
    for i, x in enumerate(videos[:MAX_ITEMS], 1):  # 逐条转成统一格式
        stat = x.get("stat") or {}
        owner = x.get("owner") or {}
        out.append(
            make_item(
                i,
                str(x.get("title", "")),
                f"https://www.bilibili.com/video/{x.get('bvid', '')}",
                int(stat.get("view", 0) or 0),
                f"{owner.get('name', '')} · {x.get('tname', '')}",
                cover=str(x.get("pic", "")),
                desc=str(x.get("desc", "")),
            )
        )
    return out


# ============ 2. B站排行榜 ============

BILI_RANK_URL = "https://api.bilibili.com/x/web-interface/ranking/v2"


def fetch_raw_bili_rank() -> Any:
    """请求 B站全站排行榜接口，返回原始 JSON."""
    return _get_json(
        BILI_RANK_URL,
        params={"rid": 0, "type": "all"},
        headers={"Referer": "https://www.bilibili.com/"},
    )


def parse_bili_rank(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """解析 B站排行榜：取 data.list 前 10 条，指标=播放量."""
    if raw.get("code") != 0:  # B站接口约定 code=0 才成功
        raise RuntimeError(f"B站排行榜接口返回错误 code={raw.get('code')}")
    items = (raw.get("data") or {}).get("list") or []
    out: list[dict[str, Any]] = []
    for i, x in enumerate(items[:MAX_ITEMS], 1):  # 逐条取出字段并拍平
        stat = x.get("stat") or {}
        owner = x.get("owner") or {}
        out.append(
            make_item(
                i,
                str(x.get("title", "")),
                f"https://www.bilibili.com/video/{x.get('bvid', '')}",
                int(stat.get("view", 0) or 0),
                f"{owner.get('name', '')} · {x.get('tname', '')}",
                cover=str(x.get("pic", "")),
                desc=str(x.get("desc", "")),
            )
        )
    return out


# ============ 3. 百度热搜 ============

BAIDU_URL = "https://top.baidu.com/api/board"


def fetch_raw_baidu() -> Any:
    """请求百度热搜榜接口，返回原始 JSON."""
    return _get_json(
        BAIDU_URL,
        params={"platform": "wise", "tab": "realtime"},
        headers={"Referer": "https://top.baidu.com/board"},
    )


def parse_baidu(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """解析百度热搜：数据嵌在 data.cards[0].content[0].content 里（兼容旧版顶层 cards），跳过置顶项."""
    data = raw.get("data")
    payload = data if isinstance(data, dict) and data.get("cards") else raw  # 新版包在 data 里，旧版在顶层
    cards = payload.get("cards") or []
    board = (cards[0].get("content") or []) if cards else []  # 第 1 步：进到第一张卡片的榜单
    content = (board[0].get("content") or []) if board else []  # 第 2 步：取出条目列表
    out: list[dict[str, Any]] = []
    for x in content:  # 第 3 步：逐条过滤并编号
        is_top = x.get("isTop")
        if is_top is True or str(is_top).lower() == "true":  # 置顶推广位（布尔或字符串 True）不算排名，跳过
            continue
        title = str(x.get("word", "")).strip()
        if not title:  # 没有标题的脏数据跳过
            continue
        rank = len(out) + 1  # 百度接口无热度值，指标就用排名
        out.append(make_item(rank, title, str(x.get("url", "")), rank, ""))
        if len(out) >= MAX_ITEMS:
            break
    return out


# ============ 4. 今日头条热榜 ============

TOUTIAO_URL = "https://www.toutiao.com/hot-event/hot-board/"


def fetch_raw_toutiao() -> Any:
    """请求今日头条热榜接口，返回原始 JSON."""
    return _get_json(
        TOUTIAO_URL,
        params={"origin": "toutiao_pc"},
        headers={"Referer": "https://www.toutiao.com/"},
    )


def parse_toutiao(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """解析今日头条热榜：data 前 10 条，指标=热度值（接口里是字符串）."""
    data = raw.get("data") or []
    out: list[dict[str, Any]] = []
    for x in data[:MAX_ITEMS]:
        title = str(x.get("Title", "")).strip()
        if not title:
            continue
        try:  # 热度值是字符串（如 "26811474"），转成数字失败按 0 处理
            metric = int(float(x.get("HotValue") or 0))
        except (TypeError, ValueError):
            metric = 0
        image = x.get("Image") or {}
        cover = str(image.get("url", "")) if isinstance(image, dict) else ""
        desc = str(x.get("LabelDesc") or "")  # 榜单标签说明，如「热点事件」
        out.append(
            make_item(
                len(out) + 1, title, str(x.get("Url", "")), metric, "",
                cover=cover, desc=desc,
            )
        )
    return out


# ============ 5. V2EX 热帖 ============

V2EX_URL = "https://www.v2ex.com/api/topics/hot.json"


def fetch_raw_v2ex() -> Any:
    """请求 V2EX 热帖接口，返回原始 JSON（直接是一个列表）."""
    return _get_json(V2EX_URL)


def parse_v2ex(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """解析 V2EX 热帖：前 10 条，指标=回复数."""
    out: list[dict[str, Any]] = []
    for x in (raw or [])[:MAX_ITEMS]:
        title = str(x.get("title", "")).strip()
        if not title:
            continue
        node = x.get("node") or {}
        member = x.get("member") or {}
        parts = []  # 附加信息拼装：节点名 + @作者
        if node.get("title"):
            parts.append(str(node["title"]))
        if member.get("username"):
            parts.append(f"@{member['username']}")
        out.append(
            make_item(
                len(out) + 1,
                title,
                str(x.get("url", "")),
                int(x.get("replies") or 0),
                " · ".join(parts),
                desc=str(x.get("content", "")),  # 帖子正文当简介
            )
        )
    return out


# ============ 6. 豆瓣电影榜 ============

DOUBAN_URL = "https://movie.douban.com/j/chart/top_list"
DOUBAN_PARAMS = {  # 豆瓣电影分类排行榜参数：type=11 动作片，interval_id=100:90 评分 9.0~10.0
    "type": 11,
    "interval_id": "100:90",
    "action": "",
    "start": 0,
    "limit": MAX_ITEMS,
}


def fetch_raw_douban() -> Any:
    """请求豆瓣电影榜单接口，返回原始 JSON（直接是一个列表）."""
    return _get_json(
        DOUBAN_URL,
        params=DOUBAN_PARAMS,
        headers={"Referer": "https://movie.douban.com/"},
    )


def parse_douban(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """解析豆瓣电影榜：前 10 条，指标=评分，附加信息=评价人数."""
    out: list[dict[str, Any]] = []
    for x in (raw or [])[:MAX_ITEMS]:
        title = str(x.get("title", "")).strip()
        if not title:
            continue
        try:
            score = float(x.get("score") or 0)  # 评分是字符串（如 "9.7"），转成小数
        except (TypeError, ValueError):
            score = 0.0
        votes = int(x.get("vote_count") or 0)
        parts = []  # 电影信息拼成简介：类型 / 地区 / 上映 / 主演
        types = x.get("types") or []
        if types:
            parts.append("类型：" + " / ".join(str(t) for t in types))
        regions = x.get("regions") or []
        if regions:
            parts.append("地区：" + " / ".join(str(r) for r in regions))
        release = str(x.get("release_date") or "").strip()
        if release:
            parts.append("上映：" + release)
        actors = x.get("actors") or []
        if actors:
            shown = " / ".join(str(a) for a in actors[:4])
            parts.append("主演：" + shown + (" 等" if len(actors) > 4 else ""))
        out.append(
            make_item(
                len(out) + 1,
                title,
                str(x.get("url", "")),
                score,
                f"{votes:,} 人评价",  # 千分位分隔，如 42,123 人评价
                cover=str(x.get("cover_url", "")),
                desc=" · ".join(parts),
            )
        )
    return out


# ============ 7. 豆瓣近年电影（近几年电影按评分排序） ============

DOUBAN_RECENT_URL = "https://movie.douban.com/j/new_search_subjects"
DOUBAN_RECENT_YEARS = 5  # 「近几年」= 最近 5 年（含今年）


def fetch_raw_douban_recent() -> Any:
    """按年份请求最近几年的电影（每年按评分排序），合并成一个列表返回."""
    current_year = datetime.now().year
    out: list[dict[str, Any]] = []
    for year in range(current_year, current_year - DOUBAN_RECENT_YEARS, -1):
        data = _get_json(
            DOUBAN_RECENT_URL,
            params={"sort": "S", "range": "0,10", "tags": f"电影,{year}", "start": 0, "limit": MAX_ITEMS},
            headers={"Referer": "https://movie.douban.com/explore"},
        )
        for x in (data or {}).get("data") or []:
            if isinstance(x, dict):
                out.append({**x, "_year": year})  # 记下所属年份，后面拼进附加信息
    return out


def parse_douban_recent(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """解析豆瓣近年电影：合并去重，只保留有评分的，按评分从高到低排序；指标=评分."""
    rows: list[tuple[str, str, float, dict[str, Any]]] = []
    seen: set[str] = set()
    for x in raw or []:
        if not isinstance(x, dict):
            continue
        title = str(x.get("title", "")).strip()
        try:
            score = float(x.get("rate") or 0)  # 评分是字符串（如 "9.3"），未出分的跳过
        except (TypeError, ValueError):
            score = 0.0
        movie_id = str(x.get("id", ""))
        if not title or score <= 0 or (movie_id and movie_id in seen):
            continue
        if movie_id:
            seen.add(movie_id)
        rows.append((title, movie_id, score, x))
    rows.sort(key=lambda row: -row[2])  # 评分高在前
    out: list[dict[str, Any]] = []
    for title, movie_id, score, x in rows[:MAX_ITEMS]:
        year = x.get("_year")
        directors = [str(d) for d in (x.get("directors") or []) if d]
        casts = [str(c) for c in (x.get("casts") or []) if c]
        subtitle_parts = []
        if year:
            subtitle_parts.append(f"{year} 年")
        if directors:
            subtitle_parts.append(directors[0])
        desc_parts = []
        if directors:
            desc_parts.append("导演：" + " / ".join(directors))
        if casts:
            shown = " / ".join(casts[:4])
            desc_parts.append("主演：" + shown + (" 等" if len(casts) > 4 else ""))
        out.append(
            make_item(
                len(out) + 1,
                title,
                str(x.get("url", "")) or f"https://movie.douban.com/subject/{movie_id}/",
                score,
                " · ".join(subtitle_parts),
                cover=str(x.get("cover", "")),
                desc=" · ".join(desc_parts),
            )
        )
    return out


# ============ 8. 网易云音乐飙升榜 ============

NETEASE_URL = "https://music.163.com/api/playlist/detail"
NETEASE_PLAYLIST_ID = 19723756  # 飙升榜的固定歌单 ID


def fetch_raw_netease() -> Any:
    """请求网易云音乐飙升榜接口，返回原始 JSON."""
    return _get_json(
        NETEASE_URL,
        params={"id": NETEASE_PLAYLIST_ID},
        headers={"Referer": "https://music.163.com/"},
    )


def parse_netease(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """解析网易云飙升榜：result.tracks 前 10 条，指标=排名（接口无可靠热度值），附加信息=歌手."""
    tracks = (raw.get("result") or {}).get("tracks") or []
    out: list[dict[str, Any]] = []
    for x in tracks[:MAX_ITEMS]:
        title = str(x.get("name", "")).strip()
        if not title:
            continue
        artists = x.get("artists") or []
        names = " / ".join(str(a.get("name", "")) for a in artists if a.get("name"))
        rank = len(out) + 1  # 网易云接口的 popularity 只有 5/100 这种无意义值，用榜单名次作指标
        album = x.get("album") or {}
        album_name = str(album.get("name", "")).strip()
        out.append(
            make_item(
                rank,
                title,
                f"https://music.163.com/#/song?id={x.get('id', '')}",
                rank,
                names,
                cover=str(album.get("picUrl", "")),
                desc=f"专辑：{album_name}" if album_name else "",
            )
        )
    return out


# ============ 9. 酷狗飙升榜 ============

KUGOU_RANK_URL = "https://m.kugou.com/rank/info/"
KUGOU_RANK_ID = 6666  # 酷狗飙升榜的固定榜单 ID
KUGOU_PAGE_SIZE = 30  # 接口每页固定返回 30 条


def fetch_raw_kugou() -> Any:
    """按页请求酷狗飙升榜（每页 30 条），合并成一个歌曲列表返回."""
    songs: list[dict[str, Any]] = []
    page = 1
    while len(songs) < MAX_ITEMS and page <= 5:
        data = _get_json(
            KUGOU_RANK_URL,
            params={"rankid": KUGOU_RANK_ID, "page": page, "json": "true"},
            headers={"Referer": "https://m.kugou.com/"},
        )
        chunk = ((data or {}).get("songs") or {}).get("list") or []
        if not chunk:
            break
        songs.extend(x for x in chunk if isinstance(x, dict))
        page += 1
    return songs


def parse_kugou(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """解析酷狗飙升榜：前 50 条，指标=排名，附加信息=歌手，简介=专辑名."""
    out: list[dict[str, Any]] = []
    for x in (raw or [])[:MAX_ITEMS]:
        if not isinstance(x, dict):
            continue
        filename = str(x.get("filename") or "")
        title = str(x.get("songname") or "").strip()  # 歌名
        singer_fallback = ""
        if " - " in filename:  # 接口里 filename 是「歌手 - 歌名」
            head, tail = filename.split(" - ", 1)
            singer_fallback = head.strip()
            if not title:
                title = tail.strip()
        if not title:
            continue
        artists = x.get("authors") or []
        names = " / ".join(
            str(a.get("author_name")) for a in artists
            if isinstance(a, dict) and a.get("author_name")
        )
        if not names:  # 兜底：h5 歌手名 → filename 前半段
            names = str(x.get("h5_author_name") or "").strip() or singer_fallback
        cover = str(x.get("album_sizable_cover") or "").replace("{size}", "400")
        album = str(x.get("remark") or "").strip()
        rank = len(out) + 1  # 接口没有单曲热度值，用榜单名次作指标
        out.append(
            make_item(
                rank,
                title,
                str(x.get("song_url", "")),
                rank,
                names,
                cover=cover,
                desc=f"专辑：{album}" if album else "",
            )
        )
    return out


# ============ 注册表：网页层按这个顺序展示 9 个榜单（来自 7 个平台） ============

SOURCES: list[dict[str, Any]] = [
    {
        "key": "bili_hot",
        "name": "B站热门",
        "metric_label": "播放量",
        "metric_kind": "value",
        "parser": parse_bili_hot,
        "fetch_raw": fetch_raw_bili_hot,
    },
    {
        "key": "bili_rank",
        "name": "B站排行榜",
        "metric_label": "播放量",
        "metric_kind": "value",
        "parser": parse_bili_rank,
        "fetch_raw": fetch_raw_bili_rank,
    },
    {
        "key": "baidu",
        "name": "百度热搜",
        "metric_label": "排名",
        "metric_kind": "rank",
        "parser": parse_baidu,
        "fetch_raw": fetch_raw_baidu,
    },
    {
        "key": "toutiao",
        "name": "今日头条",
        "metric_label": "热度值",
        "metric_kind": "value",
        "parser": parse_toutiao,
        "fetch_raw": fetch_raw_toutiao,
    },
    {
        "key": "v2ex",
        "name": "V2EX 热帖",
        "metric_label": "回复数",
        "metric_kind": "value",
        "parser": parse_v2ex,
        "fetch_raw": fetch_raw_v2ex,
    },
    {
        "key": "douban",
        "name": "豆瓣电影榜",
        "metric_label": "评分",
        "metric_kind": "value",
        "parser": parse_douban,
        "fetch_raw": fetch_raw_douban,
    },
    {
        "key": "douban_recent",
        "name": "豆瓣近年电影",
        "metric_label": "评分",
        "metric_kind": "value",
        "parser": parse_douban_recent,
        "fetch_raw": fetch_raw_douban_recent,
    },
    {
        "key": "netease",
        "name": "网易云飙升榜",
        "metric_label": "排名",
        "metric_kind": "rank",
        "parser": parse_netease,
        "fetch_raw": fetch_raw_netease,
    },
    {
        "key": "kugou",
        "name": "酷狗飙升榜",
        "metric_label": "排名",
        "metric_kind": "rank",
        "parser": parse_kugou,
        "fetch_raw": fetch_raw_kugou,
    },
]

SOURCE_MAP = {src["key"]: src for src in SOURCES}  # key → 平台配置，方便按 key 查找


def fetch_source(key: str) -> list[dict[str, Any]]:
    """抓取指定平台的实时榜单（联网），返回统一格式条目列表."""
    src = SOURCE_MAP[key]
    raw = src["fetch_raw"]()  # 第 1 步：发请求拿原始 JSON
    items = src["parser"](raw)  # 第 2 步：解析成统一格式
    if not items:  # 第 3 步：空结果视为抓取失败（多半是接口结构变了）
        raise RuntimeError(f"{src['name']} 接口返回 0 条数据")
    return items
