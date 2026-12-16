"""多平台热榜爬虫+可视化 命令行入口.

用法：
    python main.py web        打开本地网页版热榜看板（自动开浏览器）
    python main.py fetch      仅抓取 B站热门榜并缓存数据
    python main.py show       用本地缓存画 B站四张图（可离线演示）
    python main.py run        抓取+画图（命令行版演示）
"""

from __future__ import annotations  # 启用延迟求值注解，写类型提示更自由

import argparse  # 标准库：解析命令行参数
import sys  # 标准库：退出程序 / 读取控制台编码
from pathlib import Path  # 标准库：跨平台处理文件路径

from charts import format_cn, make_all, setup_chinese_font  # 画图模块
from scraper import fetch_popular, load_cache, load_cache_payload, save_cache  # 抓取模块

# 输出与缓存统一放在项目自己的 output 目录，不污染用户目录
OUT_DIR = Path(__file__).parent / "output"
CACHE_FILE = OUT_DIR / "bili_hot_cache.json"


def safe_print(text: str) -> None:
    """打印文本，自动替换当前控制台编码无法显示的字符（兼容 GBK 控制台）."""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"  # 取当前控制台实际编码
    # 先按该编码编码再解码：编码不了的字符被替换成 ?，避免控制台抛 UnicodeEncodeError
    sys.stdout.write(text.encode(encoding, errors="replace").decode(encoding) + "\n")


def print_top(items: list[dict], n: int = 5) -> None:
    """控制台打印榜单摘要."""
    safe_print(f"共 {len(items)} 条上榜视频，TOP{n}：")
    for i, x in enumerate(items[:n], 1):  # 只取前 n 条，enumerate 从 1 开始编号
        safe_print(
            f"  {i}. 《{x['title']}》 [{x['area']}] "
            f"播放 {format_cn(x['view'])}  点赞 {format_cn(x['like'])}"  # 播放/点赞用中文单位
        )


def cmd_fetch(args: argparse.Namespace) -> None:
    """fetch 子命令：抓取榜单 → 存缓存 → 打印摘要."""
    safe_print("正在抓取 B站综合热门榜...")
    items = fetch_popular(args.count)  # 第 1 步：调用抓取模块请求接口
    save_cache(items, CACHE_FILE)  # 第 2 步：连同时间戳写入 JSON 缓存
    print_top(items)  # 第 3 步：控制台打印摘要
    safe_print(f"数据已缓存到 {CACHE_FILE}")


def cmd_show(args: argparse.Namespace) -> None:
    """show 子命令：不联网，直接读本地缓存画图（离线演示用）."""
    setup_chinese_font()  # 第 1 步：探测并启用中文字体
    payload = load_cache_payload(CACHE_FILE)  # 第 2 步：读缓存 JSON 完整内容
    items = payload.get("items") or []  # 第 3 步：取出视频列表（缓存缺失则为空）
    fetched_at = payload.get("fetched_at", "未知时间")
    safe_print(f"使用缓存数据（抓取时间 {fetched_at}）")
    print_top(items)
    for p in make_all(items, OUT_DIR):  # 第 4 步：生成四张图并逐张打印路径
        safe_print(f"已生成图表：{p}")


def cmd_run(args: argparse.Namespace) -> None:
    """run 子命令：先实时抓取，失败自动降级读缓存（答辩演示主命令）."""
    items: list[dict] = []
    try:
        items = fetch_popular(args.count)  # 正常路径：实时抓取
        save_cache(items, CACHE_FILE)  # 同时刷新本地缓存
        safe_print("[OK] 实时抓取成功")
    except Exception as exc:  # 网络失败时降级到本地缓存，保证演示不中断
        safe_print(f"[警告] 实时抓取失败（{exc}），尝试使用本地缓存...")
        if CACHE_FILE.exists():  # 有缓存就顶上
            items = load_cache(CACHE_FILE)
        if not items:  # 缓存也没有 → 演示失败，退出码 1
            safe_print("[失败] 没有可用缓存，演示失败。请联网后重试。")
            sys.exit(1)
    setup_chinese_font()  # 画图前统一设置中文字体
    print_top(items)
    safe_print("[OK] 图表已生成：")
    for p in make_all(items, OUT_DIR):  # 逐张生成并打印路径
        safe_print(f"  {p}")


def cmd_web(args: argparse.Namespace) -> None:
    """web 子命令：启动本地网页看板（自动打开浏览器）."""
    from web import start_server  # 延迟导入：只有 web 子命令才需要 Flask

    start_server()


def build_parser() -> argparse.ArgumentParser:
    """定义 web/fetch/show/run 四个子命令；set_defaults 把命令绑定到对应处理函数."""
    parser = argparse.ArgumentParser(description="多平台热榜爬虫+可视化")
    sub = parser.add_subparsers(dest="command", required=True)  # 必须给出一个子命令

    p_web = sub.add_parser("web", help="打开本地网页版热榜看板（自动开浏览器）")
    p_web.set_defaults(func=cmd_web)  # 绑定处理函数

    p_fetch = sub.add_parser("fetch", help="抓取并缓存热门榜数据")
    p_fetch.add_argument("--count", type=int, default=50, help="抓取条数（≤50）")
    p_fetch.set_defaults(func=cmd_fetch)  # 绑定处理函数，之后 args.func 即 cmd_fetch

    p_show = sub.add_parser("show", help="用本地缓存画图（可离线）")
    p_show.set_defaults(func=cmd_show)

    p_run = sub.add_parser("run", help="抓取+画图（演示用）")
    p_run.add_argument("--count", type=int, default=50, help="抓取条数（≤50）")
    p_run.set_defaults(func=cmd_run)

    return parser


if __name__ == "__main__":
    # 入口：解析命令行参数，调用对应子命令函数（args.func 即 set_defaults 绑定的函数）
    args = build_parser().parse_args()
    args.func(args)
