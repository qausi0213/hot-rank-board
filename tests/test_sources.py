"""sources.py 各平台解析函数的纯逻辑单元测试（不联网）.

直接运行：python tests/test_sources.py
"""

import sys
import unittest  # Python 自带测试框架
from pathlib import Path

# 保证从项目根目录直接运行测试时也能导入项目模块
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sources import (  # noqa: E402
    SOURCES,
    make_item,
    parse_baidu,
    parse_bili_hot,
    parse_bili_rank,
    parse_douban,
    parse_douban_recent,
    parse_kugou,
    parse_netease,
    parse_toutiao,
    parse_v2ex,
)


class TestMakeItem(unittest.TestCase):
    """make_item：统一条目格式，标题/附加信息自动去空格."""

    def test_strip_and_fields(self):
        item = make_item(1, "  标题  ", "https://a.com", 100, "  补充  ")
        self.assertEqual(item["rank"], 1)
        self.assertEqual(item["title"], "标题")
        self.assertEqual(item["url"], "https://a.com")
        self.assertEqual(item["metric_value"], 100)
        self.assertEqual(item["subtitle"], "补充")
        self.assertEqual(item["cover"], "")
        self.assertEqual(item["desc"], "")

    def test_cover_and_desc(self):
        item = make_item(2, "标题", "https://a.com", 1, cover=" https://img/x.jpg ", desc="第一行\n  第二行\t")
        self.assertEqual(item["cover"], "https://img/x.jpg")
        self.assertEqual(item["desc"], "第一行 第二行")


class TestParseBiliHot(unittest.TestCase):
    """B站热门：复用 scraper.parse_items 解析并转统一格式."""

    def _raw(self):
        return {
            "code": 0,
            "message": "0",
            "data": {
                "list": [
                    {
                        "title": "热门视频",
                        "tname": "游戏",
                        "stat": {"view": 5621358, "like": 100},
                        "owner": {"name": "UP主"},
                        "bvid": "BV1xx411c7mD",
                    }
                ]
            },
        }

    def test_normal(self):
        raw = self._raw()
        raw["data"]["list"][0]["pic"] = "https://i0.hdslb.com/bfs/archive/x.jpg"
        raw["data"]["list"][0]["desc"] = "视频简介"
        items = parse_bili_hot(raw)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["rank"], 1)
        self.assertEqual(items[0]["title"], "热门视频")
        self.assertEqual(items[0]["metric_value"], 5621358)
        self.assertEqual(items[0]["subtitle"], "UP主 · 游戏")
        self.assertEqual(items[0]["url"], "https://www.bilibili.com/video/BV1xx411c7mD")
        self.assertEqual(items[0]["cover"], "https://i0.hdslb.com/bfs/archive/x.jpg")
        self.assertEqual(items[0]["desc"], "视频简介")

    def test_bad_code_raises(self):
        """接口报错（code=-412）：应抛出 RuntimeError."""
        with self.assertRaises(RuntimeError):
            parse_bili_hot({"code": -412, "data": {}})


class TestParseBiliRank(unittest.TestCase):
    """B站排行榜：播放量为指标，UP主 · 分区为附加信息."""

    def test_normal(self):
        raw = {
            "code": 0,
            "data": {
                "list": [
                    {
                        "title": "排行第一",
                        "bvid": "BV1yy",
                        "tname": "动画",
                        "owner": {"name": "作者A"},
                        "stat": {"view": 900000},
                    }
                ]
            },
        }
        items = parse_bili_rank(raw)
        self.assertEqual(items[0]["metric_value"], 900000)
        self.assertEqual(items[0]["subtitle"], "作者A · 动画")
        self.assertTrue(items[0]["url"].endswith("BV1yy"))

    def test_bad_code_raises(self):
        with self.assertRaises(RuntimeError):
            parse_bili_rank({"code": -509, "data": {}})


class TestParseBaidu(unittest.TestCase):
    """百度热搜：跳过置顶项，指标为排名."""

    def test_skip_top_and_rank_metric(self):
        raw = {
            "cards": [
                {
                    "content": [
                        {
                            "content": [
                                {"word": "置顶消息", "isTop": True, "url": "https://top"},
                                {"word": "热搜一", "isTop": None, "url": "https://u1"},
                                {"word": "热搜二", "url": "https://u2"},
                            ]
                        }
                    ]
                }
            ]
        }
        items = parse_baidu(raw)
        self.assertEqual([x["title"] for x in items], ["热搜一", "热搜二"])
        self.assertEqual([x["metric_value"] for x in items], [1, 2])
        self.assertEqual(items[0]["rank"], 1)

    def test_new_nested_payload(self):
        """新版接口：数据包在 data.cards 里，isTop 是字符串 'True'."""
        raw = {
            "success": 1,
            "data": {
                "cards": [
                    {
                        "content": [
                            {
                                "content": [
                                    {"word": "置顶", "isTop": "True", "url": "https://t0"},
                                    {"word": "热搜一", "isTop": "", "url": "https://u1"},
                                ]
                            }
                        ]
                    }
                ]
            },
        }
        items = parse_baidu(raw)
        self.assertEqual([x["title"] for x in items], ["热搜一"])

    def test_empty_payload(self):
        self.assertEqual(parse_baidu({}), [])


class TestParseToutiao(unittest.TestCase):
    """今日头条：热度值字符串转数字；非法值按 0 处理."""

    def test_hot_value_string(self):
        raw = {"data": [{"Title": "头条一", "HotValue": "26811474", "Url": "https://t1"}]}
        items = parse_toutiao(raw)
        self.assertEqual(items[0]["metric_value"], 26811474)
        self.assertEqual(items[0]["subtitle"], "")

    def test_bad_hot_value(self):
        raw = {"data": [{"Title": "头条一", "HotValue": "abc", "Url": "https://t1"}]}
        self.assertEqual(parse_toutiao(raw)[0]["metric_value"], 0)


class TestParseV2ex(unittest.TestCase):
    """V2EX 热帖：回复数为指标，附加信息=节点 · @作者."""

    def test_normal(self):
        raw = [
            {
                "title": "帖子",
                "url": "https://v2ex.com/t/1",
                "replies": 42,
                "node": {"title": "技术"},
                "member": {"username": "alice"},
            }
        ]
        items = parse_v2ex(raw)
        self.assertEqual(items[0]["metric_value"], 42)
        self.assertEqual(items[0]["subtitle"], "技术 · @alice")


class TestParseDouban(unittest.TestCase):
    """豆瓣电影榜：评分转小数，评价人数带千分位."""

    def test_score_and_votes(self):
        raw = [
            {
                "title": "电影",
                "url": "https://movie.douban.com/subject/1/",
                "score": "9.7",
                "vote_count": 42123,
                "cover_url": "https://img3.doubanio.com/x.jpg",
                "types": ["剧情", "犯罪"],
                "regions": ["美国"],
                "release_date": "1994-09-10",
                "actors": ["演员A", "演员B"],
            }
        ]
        items = parse_douban(raw)
        self.assertEqual(items[0]["metric_value"], 9.7)
        self.assertEqual(items[0]["subtitle"], "42,123 人评价")
        self.assertEqual(items[0]["cover"], "https://img3.doubanio.com/x.jpg")
        self.assertIn("类型：剧情 / 犯罪", items[0]["desc"])
        self.assertIn("上映：1994-09-10", items[0]["desc"])


class TestParseDoubanRecent(unittest.TestCase):
    """豆瓣近年电影：合并去重，只保留有评分的，按评分从高到低排序."""

    def test_sort_skip_and_dedupe(self):
        raw = [
            {
                "id": "1",
                "title": "低分片",
                "rate": "6.5",
                "cover": "https://img1.doubanio.com/a.jpg",
                "directors": ["导演A"],
                "casts": ["主演A", "主演B"],
                "url": "https://movie.douban.com/subject/1/",
                "_year": 2024,
            },
            {"id": "2", "title": "未出分", "rate": "", "cover": ""},
            {
                "id": "3",
                "title": "高分片",
                "rate": "9.1",
                "cover": "https://img2.doubanio.com/b.jpg",
                "directors": ["导演B"],
                "casts": ["主演C", "主演D", "主演E", "主演F", "主演G"],
                "url": "https://movie.douban.com/subject/3/",
                "_year": 2025,
            },
            {"id": "3", "title": "高分片", "rate": "9.1", "_year": 2026},
        ]
        items = parse_douban_recent(raw)
        self.assertEqual([x["title"] for x in items], ["高分片", "低分片"])
        self.assertEqual([x["rank"] for x in items], [1, 2])
        self.assertEqual(items[0]["metric_value"], 9.1)
        self.assertEqual(items[0]["subtitle"], "2025 年 · 导演B")
        self.assertEqual(items[0]["cover"], "https://img2.doubanio.com/b.jpg")
        self.assertEqual(items[0]["url"], "https://movie.douban.com/subject/3/")
        self.assertIn("导演：导演B", items[0]["desc"])
        self.assertIn("主演：主演C / 主演D / 主演E / 主演F 等", items[0]["desc"])

    def test_empty(self):
        self.assertEqual(parse_douban_recent({}), [])
        self.assertEqual(parse_douban_recent([]), [])


class TestParseNetease(unittest.TestCase):
    """网易云飙升榜：指标用榜单名次，歌手名用 / 连接；空 result 返回空列表."""

    def test_tracks_and_artists(self):
        raw = {
            "result": {
                "tracks": [
                    {
                        "name": "歌曲",
                        "id": 123,
                        "popularity": 100,
                        "artists": [{"name": "歌手A"}, {"name": "歌手B"}],
                    }
                ]
            }
        }
        items = parse_netease(raw)
        self.assertEqual(items[0]["rank"], 1)
        self.assertEqual(items[0]["metric_value"], 1)
        self.assertEqual(items[0]["subtitle"], "歌手A / 歌手B")
        self.assertIn("id=123", items[0]["url"])

    def test_empty_result(self):
        self.assertEqual(parse_netease({}), [])


class TestParseKugou(unittest.TestCase):
    """酷狗飙升榜：指标=排名，附加信息=歌手，封面模板替换成 400 尺寸."""

    def test_normal(self):
        raw = [
            {
                "songname": "歌曲A",
                "filename": "歌手A - 歌曲A",
                "hash": "ABC",
                "song_url": "https://m.kugou.com/mixsong/abc.html",
                "authors": [{"author_name": "歌手A"}, {"author_name": "歌手B"}],
                "album_sizable_cover": "http://imge.kugou.com/stdmusic/{size}/x.jpg",
                "remark": "专辑A",
            },
            {
                "filename": "歌手C - 歌曲C",
                "song_url": "https://m.kugou.com/mixsong/ccc.html",
            },
        ]
        items = parse_kugou(raw)
        self.assertEqual([x["title"] for x in items], ["歌曲A", "歌曲C"])
        self.assertEqual([x["rank"] for x in items], [1, 2])
        self.assertEqual(items[0]["metric_value"], 1)
        self.assertEqual(items[0]["subtitle"], "歌手A / 歌手B")
        self.assertEqual(items[0]["cover"], "http://imge.kugou.com/stdmusic/400/x.jpg")
        self.assertEqual(items[0]["desc"], "专辑：专辑A")
        self.assertEqual(items[1]["subtitle"], "歌手C")
        self.assertTrue(items[0]["url"].startswith("https://m.kugou.com/"))

    def test_empty(self):
        self.assertEqual(parse_kugou([]), [])


class TestSourcesRegistry(unittest.TestCase):
    """注册表：9 个平台、key 唯一、每个平台字段齐全."""

    def test_registry_complete(self):
        self.assertEqual(len(SOURCES), 9)
        keys = [s["key"] for s in SOURCES]
        self.assertEqual(len(keys), len(set(keys)))
        for s in SOURCES:
            self.assertIn(s["metric_kind"], ("value", "rank"))
            self.assertTrue(callable(s["parser"]))
            self.assertTrue(callable(s["fetch_raw"]))
            self.assertTrue(s["name"] and s["metric_label"])
        by_key = {s["key"]: s for s in SOURCES}
        self.assertEqual(by_key["baidu"]["metric_kind"], "rank")
        self.assertEqual(by_key["netease"]["metric_kind"], "rank")
        self.assertEqual(by_key["douban_recent"]["metric_kind"], "value")
        self.assertEqual(by_key["kugou"]["metric_kind"], "rank")


if __name__ == "__main__":
    unittest.main()  # 直接运行本文件即执行全部测试
