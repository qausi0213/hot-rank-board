# 多平台热榜爬虫与可视化（hot-rank-board）

Python 课程期末项目：抓取 7 个平台共 9 个公开榜单，用本地网页看板一屏浏览；
同时保留原命令行版（B站热门榜 + 四张 matplotlib 中文统计图）。

## 功能

- **多平台热榜网页版**（新增，`run.bat` 双击即用）：
  - 抓取 7 个平台共 9 个榜单各 Top50：B站热门、B站排行榜、百度热搜、今日头条热榜、V2EX 热帖、豆瓣电影榜、豆瓣近年电影（近 5 年电影按评分排序）、网易云音乐飙升榜、酷狗飙升榜
  - 顶部平台标签切换；每个平台显示 Top50 横向条形图 + 榜单明细表格（含封面缩略图与简介）；标题可点击跳转原文
  - 右上角「刷新数据」一键重抓全部平台（并行抓取，单平台失败保留旧数据并提示）
  - 本地缓存 `output/hot_cache.json`：打开页面有缓存直接用，断网也能演示
- **命令行版**（保留）：抓取 B站热门榜并生成四张图（存于 `output/` 目录）
  1. `bili_hot_top10.png` — 播放量 TOP10 横向条形图
  2. `bili_hot_areas.png` — 上榜视频分区占比饼图
  3. `bili_hot_scatter.png` — 播放量 vs 点赞数散点图
  4. `bili_hot_overview.png` — 2×2 数据总览图
- 自动探测系统中文字体，图表中文不乱码

## 快速开始

**Windows 同学：直接双击项目里的 `run.bat`。**
首次运行会自动创建虚拟环境并安装依赖（约 1 分钟），然后**自动打开浏览器**显示热榜看板
（地址 `http://127.0.0.1:8000`，若端口被占用会自动顺延；若浏览器没有自动弹出，手动在浏览器输入窗口里打印的地址即可）。
**演示期间不要关闭黑色的命令行窗口**，关掉服务就停了；按 Ctrl+C 或直接关窗口可停止。

双击 `test.bat` 可跑全部单元测试（不联网）。

> 前提：电脑已安装 **Python 3.10+**（安装时勾选 Add to PATH）。
> 没有 Python？去 https://www.python.org/downloads/ 下载安装。

### 手动命令（可选）

**第 0 步（关键）：先把终端切到项目文件夹**，任选一种：

- 在项目文件夹地址栏输入 `cmd` 回车，终端会自动定位到这里；
- 或在终端里输入 `cd `（后面加一个空格），再把项目文件夹**拖进终端窗口**，路径会自动填上。

确认成功：输入 `dir` 能看到 `main.py` 和 `requirements.txt`，再继续下面的命令。

```bash
# 1. 创建虚拟环境并安装依赖（需 Python 3.10+）
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. 打开网页版热榜看板（自动开浏览器）
venv\Scripts\python.exe main.py web

# 3. 命令行版（B站热门榜 + 四张图）
venv\Scripts\python.exe main.py run
venv\Scripts\python.exe main.py fetch        # 只抓数据并缓存
venv\Scripts\python.exe main.py show         # 用缓存画图（可离线）

# 跑全部单元测试
venv\Scripts\python.exe -m unittest discover -s tests -v
```

> 注意：以上命令必须在**项目文件夹内**执行，否则会报
> `can't open file ... No such file or directory`（找不到文件）——
> 那就是没做第 0 步。pip 下载慢可加清华镜像 `-i https://pypi.tuna.tsinghua.edu.cn/simple`。

## 项目结构

```
hot-rank-board/
├── main.py           # 命令行入口（web / fetch / show / run）
├── web.py            # 本地网页服务（Flask 路由、缓存、并行抓取、自动开浏览器）
├── sources.py        # 7 个平台共 9 个榜单抓取与解析（统一数据格式）
├── templates/
│   └── index.html    # 网页看板（单页，HTML/CSS/JS 全内联，无 CDN）
├── run.bat           # Windows 双击一键运行（自动装依赖 + 打开网页看板）
├── test.bat          # Windows 双击跑全部单元测试
├── scraper.py        # B站热门榜抓取与缓存（命令行版与 sources 复用）
├── charts.py         # matplotlib 画图（四张图 + 中文字体探测）
├── tests/
│   ├── test_pure.py     # 原命令行版纯逻辑单元测试
│   └── test_sources.py  # 多平台解析函数单元测试
├── docs/superpowers/specs/   # 设计文档
├── output/           # 运行生成的缓存与图表（已 gitignore）
├── requirements.txt
└── README.md
```

## 数据来源

均为各平台**公开**榜单接口（无需登录），请求带浏览器 UA、超时 10 秒，每平台最多取前 50 条（V2EX 官方接口固定返回 10 条）；网页版表格带封面缩略图与内容简介（封面经本地 Flask 代理加 Referer 抓取并缩放缓存，解决豆瓣等站点防盗链）：

| 平台 | 接口 |
|---|---|
| B站热门 | `api.bilibili.com/x/web-interface/popular` |
| B站排行榜 | `api.bilibili.com/x/web-interface/ranking/v2` |
| 百度热搜 | `top.baidu.com/api/board` |
| 今日头条热榜 | `www.toutiao.com/hot-event/hot-board/` |
| V2EX 热帖 | `www.v2ex.com/api/topics/hot.json` |
| 豆瓣电影榜 | `movie.douban.com/j/chart/top_list` |
| 豆瓣近年电影 | `movie.douban.com/j/new_search_subjects`（近 5 年电影，按评分排序，逐年抓取合并） |
| 网易云音乐飙升榜 | `music.163.com/api/playlist/detail` |
| 酷狗飙升榜 | `m.kugou.com/rank/info/?rankid=6666`（每页 30 条，抓 2 页凑 50 条） |

仅用于课程学习，请求频率远低于任何限制。

## 常见问题

- **图表中文显示方框？** 程序会自动探测微软雅黑/黑体等系统字体；
  若系统精简字体缺失，可安装「微软雅黑」后重跑。
- **报错 `No such file or directory` / 找不到 `requirements.txt`？**
  终端当前不在项目文件夹里：先按「手动命令」里的第 0 步 `cd` 进项目文件夹再执行。
- **网页打不开？** 看命令行窗口打印的实际地址（8000 被占用时会自动顺延到 8001–8019）；
  确认窗口没有关闭。
- **某个平台显示「刷新失败」？** 该平台接口偶尔不稳定，页面会保留上次的数据并提示；
  稍等再点一次「刷新数据」即可。
- **命令行版抓取失败？** 接口偶发不稳定时 `run` 会自动改用本地缓存出图；
  删除 `output/bili_hot_cache.json` 并联网后重试即可。

## AI 使用说明

本项目在课程允许的 AI 辅助范围内完成：

- **AI 参与**：项目结构与模块划分建议、代码初稿生成、绘图 API 用法参考、README 起草。
- **人工完成**：需求与选题确定、接口字段逐项核对与解析逻辑修正、
  中文乱码问题的定位与字体探测方案设计、缓存降级策略设计、
  单元测试用例设计、代码逐行审读与修改、真实数据下的反复运行验证。
- 所有运行结果均基于真实抓取的当日榜单数据，未经任何编造。
