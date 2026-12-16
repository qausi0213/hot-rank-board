# 多平台热榜聚合网页 —— 设计文档

日期：2026-12-16　项目：bili-hot-charts

## 1. 背景与目标

原项目只抓 B站热门榜并在命令行生成四张图。本次升级为**多平台热榜聚合网页**：

- 抓取 7 个公开榜单接口的数据，各取 Top10；
- 本机启动一个本地网页（Flask），自动打开浏览器；
- 页面提供：顶部平台标签切换、Top10 横向条形图、榜单表格、右上角「刷新数据」按钮；
- 可复现要求：他人 `git clone` 后双击 `run.bat` 即可（自动建 venv、装依赖、起服务、开浏览器）。

非目标：不做服务器部署、不做用户系统、不做数据库、不引入前端框架/CDN。

## 2. 数据源与指标

| 平台 | 接口 | 取数 | 指标 | 附加信息（subtitle） |
|---|---|---|---|---|
| B站热门 | `api.bilibili.com/x/web-interface/popular?ps=10&pn=1` | data.list 前10 | 播放量 | UP主 · 分区 |
| B站排行榜 | `api.bilibili.com/x/web-interface/ranking/v2?rid=0&type=all` | data.list 前10 | 播放量 | UP主 · 分区 |
| 百度热搜 | `top.baidu.com/api/board?platform=wise&tab=realtime` | data.cards[0].content[0].content（兼容旧版顶层 cards），跳过 isTop（布尔或字符串 True） | 排名 | 空 |
| 今日头条热榜 | `www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc` | data 前10 | 热度值 | 空 |
| V2EX 热帖 | `www.v2ex.com/api/topics/hot.json` | 前10 | 回复数 | 节点 · @作者 |
| 豆瓣电影榜 | `movie.douban.com/j/chart/top_list?type=11&interval_id=100%3A90&start=0&limit=10` | 前10 | 评分 | N 人评价 |
| 网易云音乐飙升榜 | `music.163.com/api/playlist/detail?id=19723756` | result.tracks 前10 | 排名（接口 popularity 无意义，改用名次） | 歌手 |

通用规则：请求带浏览器 UA（部分源加 Referer），超时 10 秒；每源最多 10 条，rank 从 1 编号。

## 3. 统一数据格式

API 返回（`GET /api/data` 与 `POST /api/refresh`）：

```json
{
  "updated_at": "2026-12-16 15:00:00",
  "sources": [
    {
      "key": "bili_hot",
      "name": "B站热门",
      "metric_label": "播放量",
      "metric_kind": "value",
      "fetched_at": "2026-12-16 15:00:00",
      "ok": true,
      "error": null,
      "items": [
        {"rank": 1, "title": "标题", "url": "https://...", "metric_value": 12345, "subtitle": "UP主 · 游戏"}
      ]
    }
  ]
}
```

- `metric_kind`：`value`（数值越大越热）或 `rank`（百度、网易云榜单无可靠热度值，用排名）。
- 每源最多 10 条，`rank` 为 1–10。

## 4. 架构与文件

| 文件 | 职责 |
|---|---|
| `sources.py` | 7 个平台：`parse_xxx(raw)` 纯函数解析 + `fetch_raw_xxx()` 发请求 + `SOURCES` 注册表 + `fetch_source(key)` |
| `web.py` | Flask 路由、缓存读写、并行抓取、自动开浏览器、找空闲端口 |
| `templates/index.html` | 单页前端（内联 CSS/JS，无 CDN） |
| `main.py` | 新增 `web` 子命令；保留 fetch/show/run |
| `run.bat` | 第 3 步改为启动 `main.py web` |
| `test.bat` | 改为 `python -m unittest discover -s tests -v`（跑全部测试） |
| `tests/test_sources.py` | 各平台解析函数纯逻辑测试（假数据，不联网） |
| `requirements.txt` | 增加 `flask>=3.0` |
| `README.md` | 更新功能、快速开始、项目结构、数据来源 |

数据流：

1. 双击 `run.bat` → venv 可用 → `main.py web` → Flask 监听 `127.0.0.1:8000`（被占用则顺延到 8019）并延迟 1 秒开浏览器。
2. 页面 `GET /api/data`：读 `output/hot_cache.json`，缺数据的平台现场抓取并写缓存；有缓存则直接返回（可断网演示）。
3. 点击「刷新数据」→ `POST /api/refresh`：并行重抓所有平台；成功则更新缓存；单源失败保留旧数据、标记 `ok=false` 并记录 `error`，不影响其他平台。

## 5. 前端页面

视觉方向：「当日号外 · 热榜剪报」——冷灰纸白底、墨黑正文、印章朱红作唯一强调色；宋体报头大标题 + 无衬线正文；排名数字大号宋体。

- 报头：标题「今日热榜」、副标「七个平台，一屏看完」、右侧更新时间 + 红色「刷新数据」按钮。
- 平台标签条：7 个按钮，当前平台以红色下划线标示。
- 内容区（宽屏左右两栏，窄屏上下堆叠）：
  - 左：Top10 条形图（排名、标题链接、热度条、指标值）；
  - 右：榜单表格（排名 / 标题 / 指标 / 补充信息）。
- 状态：加载中提示；单源失败时显示提示条（含错误信息与抓取时间）；空数据显示引导；刷新中按钮禁用并显示「刷新中…」。
- 条形长度：`value` → 指标 / 本榜最大值；`rank` → (条数 − 排名 + 1) / 条数。
- 无障碍：键盘可操作、`focus-visible` 可见、`prefers-reduced-motion` 下关闭过渡；不依赖 CDN 字体。

## 6. 错误处理与测试

- 抓取异常（超时 / HTTP 错误 / JSON 解析 / 业务错误码）在单源内捕获，不影响其他源。
- 缓存文件损坏按空缓存处理。
- 单元测试：7 个解析函数各有用例 + 注册表完整性 + 数值/字符串容错（缺字段不崩溃）。
- 手动验收：双击 `run.bat` → 浏览器自动打开 → 7 个标签切换正常 → 刷新可用 → 断网时仍显示缓存。
