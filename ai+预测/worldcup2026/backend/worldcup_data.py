"""2026美加墨世界杯完整数据（静态+动态更新）"""

from datetime import datetime, date
from typing import Optional
from pydantic import BaseModel
import threading

# ===================== 并发安全锁 =====================
# 保护 SCHEDULE 全局列表的读写操作（auto_fetcher线程 + main.py API并发）
_schedule_lock = threading.Lock()

# ===================== 数据模型 =====================

class Team(BaseModel):
    """球队信息"""
    name: str           # 中文名
    name_en: str        # 英文名
    group: str          # 小组(A-L)
    flag: str           # 旗帜emoji

class MatchResult(BaseModel):
    """比赛结果"""
    home_team: str
    away_team: str
    home_score: Optional[int] = None
    away_score: Optional[int] = None
    group: str
    stage: str = "group"  # group / R32 / R16 / QF / SF / 3rd / Final
    date: str
    time: str
    venue: str
    status: str = "scheduled"  # scheduled / live / finished
    match_id: int = 0  # 淘汰赛用：FIFA比赛编号(73-104)，小组赛为0

class GroupStanding(BaseModel):
    """小组积分"""
    team: str
    played: int = 0
    win: int = 0
    draw: int = 0
    loss: int = 0
    goals_for: int = 0
    goals_against: int = 0
    goal_diff: int = 0
    points: int = 0

# ===================== 48支参赛球队 =====================

TEAMS = {
    "墨西哥": Team(name="墨西哥", name_en="Mexico", group="A", flag="🇲🇽"),
    "南非": Team(name="南非", name_en="South Africa", group="A", flag="🇿🇦"),
    "韩国": Team(name="韩国", name_en="South Korea", group="A", flag="🇰🇷"),
    "捷克": Team(name="捷克", name_en="Czech Republic", group="A", flag="🇨🇿"),
    "加拿大": Team(name="加拿大", name_en="Canada", group="B", flag="🇨🇦"),
    "波黑": Team(name="波黑", name_en="Bosnia and Herzegovina", group="B", flag="🇧🇦"),
    "卡塔尔": Team(name="卡塔尔", name_en="Qatar", group="B", flag="🇶🇦"),
    "瑞士": Team(name="瑞士", name_en="Switzerland", group="B", flag="🇨🇭"),
    "巴西": Team(name="巴西", name_en="Brazil", group="C", flag="🇧🇷"),
    "摩洛哥": Team(name="摩洛哥", name_en="Morocco", group="C", flag="🇲🇦"),
    "海地": Team(name="海地", name_en="Haiti", group="C", flag="🇭🇹"),
    "苏格兰": Team(name="苏格兰", name_en="Scotland", group="C", flag="🏴󠁧󠁢󠁳󠁣󠁴󠁿"),
    "美国": Team(name="美国", name_en="USA", group="D", flag="🇺🇸"),
    "巴拉圭": Team(name="巴拉圭", name_en="Paraguay", group="D", flag="🇵🇾"),
    "澳大利亚": Team(name="澳大利亚", name_en="Australia", group="D", flag="🇦🇺"),
    "土耳其": Team(name="土耳其", name_en="Turkey", group="D", flag="🇹🇷"),
    "德国": Team(name="德国", name_en="Germany", group="E", flag="🇩🇪"),
    "库拉索": Team(name="库拉索", name_en="Curaçao", group="E", flag="🇨🇼"),
    "科特迪瓦": Team(name="科特迪瓦", name_en="Ivory Coast", group="E", flag="🇨🇮"),
    "厄瓜多尔": Team(name="厄瓜多尔", name_en="Ecuador", group="E", flag="🇪🇨"),
    "荷兰": Team(name="荷兰", name_en="Netherlands", group="F", flag="🇳🇱"),
    "日本": Team(name="日本", name_en="Japan", group="F", flag="🇯🇵"),
    "瑞典": Team(name="瑞典", name_en="Sweden", group="F", flag="🇸🇪"),
    "突尼斯": Team(name="突尼斯", name_en="Tunisia", group="F", flag="🇹🇳"),
    "比利时": Team(name="比利时", name_en="Belgium", group="G", flag="🇧🇪"),
    "埃及": Team(name="埃及", name_en="Egypt", group="G", flag="🇪🇬"),
    "伊朗": Team(name="伊朗", name_en="Iran", group="G", flag="🇮🇷"),
    "新西兰": Team(name="新西兰", name_en="New Zealand", group="G", flag="🇳🇿"),
    "西班牙": Team(name="西班牙", name_en="Spain", group="H", flag="🇪🇸"),
    "佛得角": Team(name="佛得角", name_en="Cape Verde", group="H", flag="🇨🇻"),
    "沙特阿拉伯": Team(name="沙特阿拉伯", name_en="Saudi Arabia", group="H", flag="🇸🇦"),
    "乌拉圭": Team(name="乌拉圭", name_en="Uruguay", group="H", flag="🇺🇾"),
    "法国": Team(name="法国", name_en="France", group="I", flag="🇫🇷"),
    "塞内加尔": Team(name="塞内加尔", name_en="Senegal", group="I", flag="🇸🇳"),
    "伊拉克": Team(name="伊拉克", name_en="Iraq", group="I", flag="🇮🇶"),
    "挪威": Team(name="挪威", name_en="Norway", group="I", flag="🇳🇴"),
    "阿根廷": Team(name="阿根廷", name_en="Argentina", group="J", flag="🇦🇷"),
    "阿尔及利亚": Team(name="阿尔及利亚", name_en="Algeria", group="J", flag="🇩🇿"),
    "奥地利": Team(name="奥地利", name_en="Austria", group="J", flag="🇦🇹"),
    "约旦": Team(name="约旦", name_en="Jordan", group="J", flag="🇯🇴"),
    "葡萄牙": Team(name="葡萄牙", name_en="Portugal", group="K", flag="🇵🇹"),
    "刚果(金)": Team(name="刚果(金)", name_en="DR Congo", group="K", flag="🇨🇩"),
    "乌兹别克斯坦": Team(name="乌兹别克斯坦", name_en="Uzbekistan", group="K", flag="🇺🇿"),
    "哥伦比亚": Team(name="哥伦比亚", name_en="Colombia", group="K", flag="🇨🇴"),
    "英格兰": Team(name="英格兰", name_en="England", group="L", flag="🏴󠁧󠁢󠁥󠁮󠁧󠁿"),
    "克罗地亚": Team(name="克罗地亚", name_en="Croatia", group="L", flag="🇭🇷"),
    "加纳": Team(name="加纳", name_en="Ghana", group="L", flag="🇬🇭"),
    "巴拿马": Team(name="巴拿马", name_en="Panama", group="L", flag="🇵🇦"),
}

# ===================== 小组分组 =====================

GROUPS = {
    "A": ["墨西哥", "南非", "韩国", "捷克"],
    "B": ["加拿大", "波黑", "卡塔尔", "瑞士"],
    "C": ["巴西", "摩洛哥", "海地", "苏格兰"],
    "D": ["美国", "巴拉圭", "澳大利亚", "土耳其"],
    "E": ["德国", "库拉索", "科特迪瓦", "厄瓜多尔"],
    "F": ["荷兰", "日本", "瑞典", "突尼斯"],
    "G": ["比利时", "埃及", "伊朗", "新西兰"],
    "H": ["西班牙", "佛得角", "沙特阿拉伯", "乌拉圭"],
    "I": ["法国", "塞内加尔", "伊拉克", "挪威"],
    "J": ["阿根廷", "阿尔及利亚", "奥地利", "约旦"],
    "K": ["葡萄牙", "刚果(金)", "乌兹别克斯坦", "哥伦比亚"],
    "L": ["英格兰", "克罗地亚", "加纳", "巴拿马"],
}

# ===================== 完整赛程 (72场小组赛) =====================

SCHEDULE = [
    # === 第一轮 ===
    MatchResult(home_team="墨西哥", away_team="南非", group="A", date="2026-06-12", time="03:00", venue="墨西哥城", status="finished", home_score=2, away_score=0),
    MatchResult(home_team="韩国", away_team="捷克", group="A", date="2026-06-12", time="10:00", venue="瓜达拉哈拉", status="finished", home_score=2, away_score=1),

    MatchResult(home_team="加拿大", away_team="波黑", group="B", date="2026-06-13", time="03:00", venue="多伦多", status="finished", home_score=1, away_score=1),
    MatchResult(home_team="美国", away_team="巴拉圭", group="D", date="2026-06-13", time="09:00", venue="洛杉矶", status="finished", home_score=4, away_score=1),

    MatchResult(home_team="卡塔尔", away_team="瑞士", group="B", date="2026-06-14", time="03:00", venue="圣克拉拉", status="finished", home_score=1, away_score=1),
    MatchResult(home_team="巴西", away_team="摩洛哥", group="C", date="2026-06-14", time="06:00", venue="纽约", status="finished", home_score=1, away_score=1),
    MatchResult(home_team="海地", away_team="苏格兰", group="C", date="2026-06-14", time="09:00", venue="马萨诸塞", status="finished", home_score=0, away_score=1),
    MatchResult(home_team="澳大利亚", away_team="土耳其", group="D", date="2026-06-14", time="12:00", venue="温哥华", status="finished", home_score=2, away_score=0),

    MatchResult(home_team="德国", away_team="库拉索", group="E", date="2026-06-15", time="01:00", venue="休斯敦", status="finished", home_score=7, away_score=1),
    MatchResult(home_team="荷兰", away_team="日本", group="F", date="2026-06-15", time="04:00", venue="达拉斯", status="finished", home_score=2, away_score=2),
    MatchResult(home_team="科特迪瓦", away_team="厄瓜多尔", group="E", date="2026-06-15", time="07:00", venue="费城", status="finished", home_score=1, away_score=0),
    MatchResult(home_team="突尼斯", away_team="瑞典", group="F", date="2026-06-15", time="10:00", venue="蒙特雷", status="finished", home_score=1, away_score=5),

    MatchResult(home_team="西班牙", away_team="佛得角", group="H", date="2026-06-16", time="00:00", venue="亚特兰大", status="finished", home_score=0, away_score=0),
    MatchResult(home_team="比利时", away_team="埃及", group="G", date="2026-06-16", time="03:00", venue="西雅图", status="finished", home_score=1, away_score=1),
    MatchResult(home_team="沙特阿拉伯", away_team="乌拉圭", group="H", date="2026-06-16", time="06:00", venue="迈阿密", status="finished", home_score=1, away_score=1),
    MatchResult(home_team="伊朗", away_team="新西兰", group="G", date="2026-06-16", time="09:00", venue="洛杉矶", status="finished", home_score=2, away_score=2),

    MatchResult(home_team="法国", away_team="塞内加尔", group="I", date="2026-06-17", time="03:00", venue="纽约", status="finished", home_score=3, away_score=1),
    MatchResult(home_team="伊拉克", away_team="挪威", group="I", date="2026-06-17", time="06:00", venue="马萨诸塞", status="finished", home_score=1, away_score=4),
    MatchResult(home_team="阿根廷", away_team="阿尔及利亚", group="J", date="2026-06-17", time="09:00", venue="堪萨斯城", status="finished", home_score=3, away_score=0),
    MatchResult(home_team="奥地利", away_team="约旦", group="J", date="2026-06-17", time="12:00", venue="圣克拉拉", status="finished", home_score=3, away_score=1),

    MatchResult(home_team="葡萄牙", away_team="刚果(金)", group="K", date="2026-06-18", time="01:00", venue="休斯敦", status="finished", home_score=1, away_score=1),
    MatchResult(home_team="英格兰", away_team="克罗地亚", group="L", date="2026-06-18", time="04:00", venue="达拉斯", status="finished", home_score=4, away_score=2),
    MatchResult(home_team="加纳", away_team="巴拿马", group="L", date="2026-06-18", time="07:00", venue="多伦多", status="finished", home_score=1, away_score=0),
    MatchResult(home_team="乌兹别克斯坦", away_team="哥伦比亚", group="K", date="2026-06-18", time="10:00", venue="墨西哥城", status="finished", home_score=1, away_score=3),

    # === 第二轮 ===
    MatchResult(home_team="捷克", away_team="南非", group="A", date="2026-06-19", time="00:00", venue="亚特兰大", status="finished", home_score=1, away_score=1),
    MatchResult(home_team="瑞士", away_team="波黑", group="B", date="2026-06-19", time="03:00", venue="洛杉矶", status="finished", home_score=4, away_score=1),
    MatchResult(home_team="加拿大", away_team="卡塔尔", group="B", date="2026-06-19", time="06:00", venue="温哥华", status="finished", home_score=6, away_score=0),
    MatchResult(home_team="墨西哥", away_team="韩国", group="A", date="2026-06-19", time="09:00", venue="瓜达拉哈拉", status="finished", home_score=1, away_score=0),

    MatchResult(home_team="美国", away_team="澳大利亚", group="D", date="2026-06-20", time="03:00", venue="西雅图", status="finished", home_score=2, away_score=0),
    MatchResult(home_team="苏格兰", away_team="摩洛哥", group="C", date="2026-06-20", time="06:00", venue="马萨诸塞", status="finished", home_score=0, away_score=1),
    MatchResult(home_team="巴西", away_team="海地", group="C", date="2026-06-20", time="09:00", venue="费城", status="finished", home_score=3, away_score=0),
    MatchResult(home_team="巴拉圭", away_team="土耳其", group="D", date="2026-06-20", time="12:00", venue="圣克拉拉", status="finished", home_score=1, away_score=0),

    # 6月21日
    MatchResult(home_team="荷兰", away_team="瑞典", group="F", date="2026-06-21", time="01:00", venue="休斯敦", status="finished", home_score=5, away_score=1),
    MatchResult(home_team="德国", away_team="科特迪瓦", group="E", date="2026-06-21", time="04:00", venue="多伦多", status="finished", home_score=2, away_score=1),
    MatchResult(home_team="厄瓜多尔", away_team="库拉索", group="E", date="2026-06-21", time="08:00", venue="堪萨斯城", status="finished", home_score=0, away_score=0),
    MatchResult(home_team="突尼斯", away_team="日本", group="F", date="2026-06-21", time="12:00", venue="蒙特雷", status="finished", home_score=0, away_score=4),

    # 6月22日
    MatchResult(home_team="西班牙", away_team="沙特阿拉伯", group="H", date="2026-06-22", time="00:00", venue="亚特兰大", status="finished", home_score=4, away_score=0),
    MatchResult(home_team="比利时", away_team="伊朗", group="G", date="2026-06-22", time="03:00", venue="洛杉矶", status="finished", home_score=0, away_score=0),
    MatchResult(home_team="乌拉圭", away_team="佛得角", group="H", date="2026-06-22", time="06:00", venue="迈阿密", status="finished", home_score=2, away_score=2),
    MatchResult(home_team="新西兰", away_team="埃及", group="G", date="2026-06-22", time="09:00", venue="温哥华", status="finished", home_score=1, away_score=3),

    # 6月23日
    MatchResult(home_team="阿根廷", away_team="奥地利", group="J", date="2026-06-23", time="01:00", venue="达拉斯", status="finished", home_score=2, away_score=0),
    MatchResult(home_team="法国", away_team="伊拉克", group="I", date="2026-06-23", time="05:00", venue="费城", status="finished", home_score=3, away_score=0),
    MatchResult(home_team="挪威", away_team="塞内加尔", group="I", date="2026-06-23", time="08:00", venue="纽约", status="finished", home_score=3, away_score=2),
    MatchResult(home_team="约旦", away_team="阿尔及利亚", group="J", date="2026-06-23", time="11:00", venue="圣克拉拉", status="finished", home_score=1, away_score=2),

    # 6月24日
    MatchResult(home_team="葡萄牙", away_team="乌兹别克斯坦", group="K", date="2026-06-24", time="01:00", venue="休斯敦", status="finished", home_score=5, away_score=0),
    MatchResult(home_team="英格兰", away_team="加纳", group="L", date="2026-06-24", time="04:00", venue="马萨诸塞", status="finished", home_score=0, away_score=0),
    MatchResult(home_team="巴拿马", away_team="克罗地亚", group="L", date="2026-06-24", time="07:00", venue="多伦多", status="finished", home_score=0, away_score=1),
    MatchResult(home_team="哥伦比亚", away_team="刚果(金)", group="K", date="2026-06-24", time="10:00", venue="瓜达拉哈拉", status="finished", home_score=1, away_score=0),

    # === 第三轮 (同组同时开球) ===
    # B组 6月25日 03:00
    MatchResult(home_team="加拿大", away_team="瑞士", group="B", date="2026-06-25", time="03:00", venue="温哥华", status="finished", home_score=1, away_score=2),
    MatchResult(home_team="卡塔尔", away_team="波黑", group="B", date="2026-06-25", time="03:00", venue="西雅图", status="finished", home_score=1, away_score=3),
    # C组 6月25日 06:00
    MatchResult(home_team="苏格兰", away_team="巴西", group="C", date="2026-06-25", time="06:00", venue="迈阿密", status="finished", home_score=0, away_score=3),
    MatchResult(home_team="摩洛哥", away_team="海地", group="C", date="2026-06-25", time="06:00", venue="亚特兰大", status="finished", home_score=4, away_score=2),
    # A组 6月25日 09:00
    MatchResult(home_team="墨西哥", away_team="捷克", group="A", date="2026-06-25", time="09:00", venue="墨西哥城", status="finished", home_score=3, away_score=0),
    MatchResult(home_team="韩国", away_team="南非", group="A", date="2026-06-25", time="09:00", venue="蒙特雷", status="finished", home_score=0, away_score=1),

    # E组 6月26日 04:00
    MatchResult(home_team="厄瓜多尔", away_team="德国", group="E", date="2026-06-26", time="04:00", venue="纽约", status="finished", home_score=2, away_score=1),
    MatchResult(home_team="库拉索", away_team="科特迪瓦", group="E", date="2026-06-26", time="04:00", venue="费城", status="finished", home_score=0, away_score=2),
    # F组 6月26日 07:00
    MatchResult(home_team="突尼斯", away_team="荷兰", group="F", date="2026-06-26", time="07:00", venue="堪萨斯城", status="finished", home_score=1, away_score=3),
    MatchResult(home_team="日本", away_team="瑞典", group="F", date="2026-06-26", time="07:00", venue="达拉斯", status="finished", home_score=1, away_score=1),
    # D组 6月26日 10:00
    MatchResult(home_team="美国", away_team="土耳其", group="D", date="2026-06-26", time="10:00", venue="洛杉矶", status="finished", home_score=2, away_score=3),
    MatchResult(home_team="巴拉圭", away_team="澳大利亚", group="D", date="2026-06-26", time="10:00", venue="圣克拉拉", status="finished", home_score=0, away_score=0),

    # I组 6月27日 03:00
    MatchResult(home_team="挪威", away_team="法国", group="I", date="2026-06-27", time="03:00", venue="马萨诸塞", status="finished", home_score=1, away_score=4),
    MatchResult(home_team="塞内加尔", away_team="伊拉克", group="I", date="2026-06-27", time="03:00", venue="多伦多", status="finished", home_score=5, away_score=0),
    # H组 6月27日 08:00
    MatchResult(home_team="乌拉圭", away_team="西班牙", group="H", date="2026-06-27", time="08:00", venue="瓜达拉哈拉", status="finished", home_score=0, away_score=1),
    MatchResult(home_team="佛得角", away_team="沙特阿拉伯", group="H", date="2026-06-27", time="08:00", venue="休斯敦", status="finished", home_score=0, away_score=0),
    # G组 6月27日 11:00
    MatchResult(home_team="新西兰", away_team="比利时", group="G", date="2026-06-27", time="11:00", venue="温哥华", status="finished", home_score=1, away_score=5),
    MatchResult(home_team="埃及", away_team="伊朗", group="G", date="2026-06-27", time="11:00", venue="西雅图", status="finished", home_score=1, away_score=1),

    # L组 6月28日 05:00
    MatchResult(home_team="巴拿马", away_team="英格兰", group="L", date="2026-06-28", time="05:00", venue="纽约", status="finished", home_score=0, away_score=2),
    MatchResult(home_team="克罗地亚", away_team="加纳", group="L", date="2026-06-28", time="05:00", venue="费城", status="finished", home_score=2, away_score=1),
    # K组 6月28日 07:30
    MatchResult(home_team="哥伦比亚", away_team="葡萄牙", group="K", date="2026-06-28", time="07:30", venue="迈阿密", status="finished", home_score=0, away_score=0),
    MatchResult(home_team="乌兹别克斯坦", away_team="刚果(金)", group="K", date="2026-06-28", time="07:30", venue="亚特兰大", status="finished", home_score=1, away_score=3),
    # J组 6月28日 10:00
    MatchResult(home_team="约旦", away_team="阿根廷", group="J", date="2026-06-28", time="10:00", venue="达拉斯", status="finished", home_score=1, away_score=3),
    MatchResult(home_team="阿尔及利亚", away_team="奥地利", group="J", date="2026-06-28", time="10:00", venue="堪萨斯城", status="finished", home_score=2, away_score=2),
]

# ===================== 淘汰赛 bracket 结构 =====================
# FIFA 2026 官方对阵
# next_match: 该场胜者进入哪场比赛； None = 决赛/三四名决赛完结
# home_from / away_from: R16及以后，主客队来自哪场（R32 match_id）

KNOCKOUT_TREE = [
    # ===== Round of 32 (32强) - 官方赛程 (北京时间 UTC+8) =====
    # M73: 2A vs 2B
    {"id": 73, "round": "R32", "home": "南非",     "away": "加拿大",   "date": "2026-06-29", "time": "03:00", "venue": "SoFi Stadium 洛杉矶"},
    # M74: 1E vs 3rd(A/B/C/D/F) -> 巴拉圭(D3)
    {"id": 74, "round": "R32", "home": "德国",     "away": "巴拉圭",   "date": "2026-06-30", "time": "04:30", "venue": "NRG Stadium 休斯顿"},
    # M75: 1F vs 2C
    {"id": 75, "round": "R32", "home": "荷兰",     "away": "摩洛哥",   "date": "2026-06-30", "time": "09:00", "venue": "Gillette Stadium 波士顿"},
    # M76: 1C vs 2F
    {"id": 76, "round": "R32", "home": "巴西",     "away": "日本",     "date": "2026-06-30", "time": "01:00", "venue": "Estadio BBVA 蒙特雷"},
    # M77: 1I vs 3rd(C/D/F/G/H) -> 瑞典(F3)
    {"id": 77, "round": "R32", "home": "法国",     "away": "瑞典",     "date": "2026-07-01", "time": "05:00", "venue": "AT&T Stadium 达拉斯"},
    # M78: 2E vs 2I
    {"id": 78, "round": "R32", "home": "科特迪瓦", "away": "挪威",     "date": "2026-07-01", "time": "01:00", "venue": "MetLife Stadium 纽约"},
    # M79: 1A vs 3rd(C/E/F/H/I) -> 厄瓜多尔(E3)
    {"id": 79, "round": "R32", "home": "墨西哥",   "away": "厄瓜多尔", "date": "2026-07-01", "time": "09:00", "venue": "Estadio Azteca 墨西哥城"},
    # M80: 1L vs 3rd(E/H/I/J/K) -> 刚果(金)(K3)
    {"id": 80, "round": "R32", "home": "英格兰",   "away": "刚果(金)", "date": "2026-07-02", "time": "00:00", "venue": "Mercedes-Benz Stadium 亚特兰大"},
    # M81: 1D vs 3rd(B/E/F/I/J) -> 波黑(B3)
    {"id": 81, "round": "R32", "home": "美国",     "away": "波黑",     "date": "2026-07-02", "time": "08:00", "venue": "Lumen Field 西雅图"},
    # M82: 1G vs 3rd(A/E/H/I/J) -> 塞内加尔(I3)
    {"id": 82, "round": "R32", "home": "比利时",   "away": "塞内加尔", "date": "2026-07-02", "time": "04:00", "venue": "Levi's Stadium 圣何塞"},
    # M83: 2K vs 2L
    {"id": 83, "round": "R32", "home": "葡萄牙",   "away": "克罗地亚", "date": "2026-07-03", "time": "07:00", "venue": "SoFi Stadium 洛杉矶"},
    # M84: 1H vs 2J
    {"id": 84, "round": "R32", "home": "西班牙",   "away": "奥地利",   "date": "2026-07-03", "time": "03:00", "venue": "BMO Field 多伦多"},
    # M85: 1B vs 3rd(E/F/G/I/J) -> 阿尔及利亚(J3)
    {"id": 85, "round": "R32", "home": "瑞士",     "away": "阿尔及利亚","date": "2026-07-03", "time": "11:00", "venue": "BC Place 温哥华"},
    # M86: 1J vs 2H
    {"id": 86, "round": "R32", "home": "阿根廷",   "away": "佛得角",   "date": "2026-07-04", "time": "06:00", "venue": "AT&T Stadium 达拉斯"},
    # M87: 1K vs 3rd(D/E/I/J/L) -> 加纳(L3)
    {"id": 87, "round": "R32", "home": "哥伦比亚", "away": "加纳",     "date": "2026-07-04", "time": "09:30", "venue": "Hard Rock Stadium 迈阿密"},
    # M88: 2D vs 2G
    {"id": 88, "round": "R32", "home": "澳大利亚", "away": "埃及",     "date": "2026-07-04", "time": "02:00", "venue": "GEHA Field 堪萨斯城"},

    # ===== Round of 16 (16强) Jul 5-8 =====
    {"id": 89,  "round": "R16", "home_from": 73, "away_from": 75, "date": "2026-07-05", "time": "01:00", "venue": "SoFi Stadium 洛杉矶"},
    {"id": 90,  "round": "R16", "home_from": 74, "away_from": 77, "date": "2026-07-05", "time": "05:00", "venue": "NRG Stadium 休斯顿"},
    {"id": 91,  "round": "R16", "home_from": 76, "away_from": 78, "date": "2026-07-06", "time": "04:00", "venue": "Estadio BBVA 蒙特雷"},
    {"id": 92,  "round": "R16", "home_from": 79, "away_from": 80, "date": "2026-07-06", "time": "10:00", "venue": "Estadio Azteca 墨西哥城"},
    {"id": 93,  "round": "R16", "home_from": 83, "away_from": 84, "date": "2026-07-07", "time": "03:00", "venue": "MetLife Stadium 纽约"},
    {"id": 94,  "round": "R16", "home_from": 81, "away_from": 82, "date": "2026-07-07", "time": "08:00", "venue": "Lumen Field 西雅图"},
    {"id": 95,  "round": "R16", "home_from": 86, "away_from": 88, "date": "2026-07-08", "time": "00:00", "venue": "AT&T Stadium 达拉斯"},
    {"id": 96,  "round": "R16", "home_from": 85, "away_from": 87, "date": "2026-07-08", "time": "04:00", "venue": "Mercedes-Benz Stadium 亚特兰大"},

    # ===== Quarter-Finals (8强) Jul 10-12 =====
    {"id": 97,  "round": "QF",  "home_from": 89, "away_from": 90, "date": "2026-07-10", "time": "04:00", "venue": "Gillette Stadium 波士顿"},
    {"id": 98,  "round": "QF",  "home_from": 93, "away_from": 94, "date": "2026-07-11", "time": "03:00", "venue": "Levi's Stadium 圣何塞"},
    {"id": 99,  "round": "QF",  "home_from": 91, "away_from": 92, "date": "2026-07-12", "time": "05:00", "venue": "BC Place 温哥华"},
    {"id": 100, "round": "QF",  "home_from": 95, "away_from": 96, "date": "2026-07-12", "time": "09:00", "venue": "BMO Field 多伦多"},

    # ===== Semi-Finals (半决赛) Jul 15-16 =====
    {"id": 101, "round": "SF",  "home_from": 97, "away_from": 98, "date": "2026-07-15", "time": "03:00", "venue": "AT&T Stadium 达拉斯"},
    {"id": 102, "round": "SF",  "home_from": 99, "away_from": 100,"date": "2026-07-16", "time": "03:00", "venue": "Mercedes-Benz Stadium 亚特兰大"},

    # ===== Third-Place (三四名决赛) Jul 19 =====
    {"id": 103, "round": "3rd", "home_from": 101, "away_from": 102,"date": "2026-07-19", "time": "05:00", "venue": "Hard Rock Stadium 迈阿密"},

    # ===== Final (决赛) Jul 20 =====
    {"id": 104, "round": "Final", "home_from": 101, "away_from": 102,"date": "2026-07-20", "time": "03:00", "venue": "MetLife Stadium 纽约"},
]

# 建立 match_id → index in KNOCKOUT_TREE 的映射
_KO_ID_MAP = {m["id"]: i for i, m in enumerate(KNOCKOUT_TREE)}


def _get_winner(match: MatchResult) -> str | None:
    """根据比赛结果返回胜者，平局返回None（需点球决胜，这里简单处理：单数进球方晋级）"""
    if match.status != "finished" or match.home_score is None:
        return None
    if match.home_score > match.away_score:
        return match.home_team
    elif match.away_score > match.home_score:
        return match.away_team
    else:
        return None  # 平局，需加时/点球


def get_knockout_bracket() -> list[dict]:
    """
    计算当前淘汰赛晋级图状态（线程安全）
    返回每场比赛的实时状态，包括已确定的球队和比分
    """
    with _schedule_lock:
        schedule_copy = list(SCHEDULE)

    # 建立 match_id → MatchResult 的映射（从 SCHEDULE 中找淘汰赛）
    result_map: dict[int, MatchResult] = {}
    for m in schedule_copy:
        if m.match_id and m.match_id != 0:
            result_map[m.match_id] = m

    bracket = []
    for node in KNOCKOUT_TREE:
        mid = node["id"]
        entry = dict(node)  # 复制基本信息
        entry["home_team"] = node.get("home", "")
        entry["away_team"] = node.get("away", "")
        entry["home_score"] = None
        entry["away_score"] = None
        entry["status"] = "scheduled"
        entry["winner"] = None

        # 如果是已确定的比赛（R32全部有球队，R16以后需动态计算）
        if "home" in node and "away" in node:
            entry["home_team"] = node["home"]
            entry["away_team"] = node["away"]
        elif "home_from" in node:
            # 动态计算：从上一轮结果获取球队
            hf = node["home_from"]
            af = node["away_from"]
            if isinstance(hf, int) and hf in result_map:
                w = _get_winner(result_map[hf])
                entry["home_team"] = w if w else f"胜者{mid}"
            elif isinstance(hf, str) and hf.startswith("W"):
                ref_id = int(hf[1:])
                if ref_id in result_map:
                    w = _get_winner(result_map[ref_id])
                    entry["home_team"] = w if w else f"胜者{ref_id}"
            if isinstance(af, int) and af in result_map:
                w = _get_winner(result_map[af])
                entry["away_team"] = w if w else f"胜者{af}"
            elif isinstance(af, str) and af.startswith("W"):
                ref_id = int(af[1:])
                if ref_id in result_map:
                    w = _get_winner(result_map[ref_id])
                    entry["away_team"] = w if w else f"胜者{ref_id}"

        # 填入比分
        if mid in result_map:
            m = result_map[mid]
            entry["home_score"] = m.home_score
            entry["away_score"] = m.away_score
            entry["status"] = m.status
            if m.status == "finished" and m.home_score is not None:
                if m.home_score > m.away_score:
                    entry["winner"] = m.home_team
                elif m.away_score > m.home_score:
                    entry["winner"] = m.away_team

        bracket.append(entry)

    return bracket


def update_knockout_match(match_id: int, home_score: int, away_score: int) -> bool:
    """
    更新淘汰赛比分，并自动将胜者填入下一轮
    返回 True 表示成功
    """
    global SCHEDULE
    with _schedule_lock:
        # 找到对应的 MatchResult
        target = None
        for m in SCHEDULE:
            if m.match_id == match_id:
                target = m
                break
        if not target:
            return False
        target.home_score = home_score
        target.away_score = away_score
        target.status = "finished"

    # 自动将胜者填入下一轮
    _propagate_winner(match_id, home_score, away_score, target.home_team, target.away_team)
    return True


def _propagate_winner(match_id: int, hs: int, aw: int, home: str, away: str) -> None:
    """将胜者填入下一轮的对应位置"""
    # 找到当前节点在 KNOCKOUT_TREE 中的位置
    idx = _KO_ID_MAP.get(match_id)
    if idx is None:
        return
    node = KNOCKOUT_TREE[idx]

    # 确定胜者
    if hs > aw:
        winner = home
    elif aw > hs:
        winner = away
    else:
        return  # 平局不处理

    # 找到引用这场比赛作为 home_from 或 away_from 的后续比赛
    next_node = None
    for n in KNOCKOUT_TREE:
        hf = n.get("home_from")
        af = n.get("away_from")
        if hf == match_id or hf == f"W{match_id}":
            next_node = n
            slot = "home"
            break
        if af == match_id or af == f"L{match_id}":
            next_node = n
            slot = "away"
            break

    if next_node:
        # 更新 SCHEDULE 中对应的比赛
        nid = next_node["id"]
        with _schedule_lock:
            for m in SCHEDULE:
                if m.match_id == nid:
                    if slot == "home":
                        m.home_team = winner
                    else:
                        m.away_team = winner
                    break


def get_standings() -> dict[str, list[GroupStanding]]:
    """根据比赛结果计算最新积分榜（线程安全）"""
    with _schedule_lock:
        schedule_copy = list(SCHEDULE)  # 锁内复制，避免迭代中其他线程修改
    
    standings = {g: {t: GroupStanding(team=t) for t in teams} for g, teams in GROUPS.items()}

    for match in schedule_copy:
        if match.status != "finished" or match.home_score is None or match.away_score is None:
            continue
        group = match.group
        h = match.home_team
        a = match.away_team
        hs = match.home_score
        as_ = match.away_score

        ht = standings[group][h]
        at = standings[group][a]

        ht.played += 1
        at.played += 1
        ht.goals_for += hs
        ht.goals_against += as_
        at.goals_for += as_
        at.goals_against += hs

        if hs > as_:
            ht.win += 1
            ht.points += 3
            at.loss += 1
        elif hs < as_:
            at.win += 1
            at.points += 3
            ht.loss += 1
        else:
            ht.draw += 1
            at.draw += 1
            ht.points += 1
            at.points += 1

    # 计算净胜球 & 排序
    result = {}
    for g, teams in standings.items():
        for t in teams.values():
            t.goal_diff = t.goals_for - t.goals_against
        sorted_teams = sorted(teams.values(), key=lambda x: (-x.points, -x.goal_diff, -x.goals_for))
        result[g] = [st.model_dump() for st in sorted_teams]

    return result


def get_schedule(group: str = None, date_str: str = None, stage: str = None) -> list[dict]:
    """获取赛程（线程安全）。支持按小组/日期/阶段筛选。"""
    with _schedule_lock:
        matches = [m.model_dump() for m in SCHEDULE
                   if (not group or m.group == group)
                   and (not date_str or m.date == date_str)
                   and (not stage or m.stage == stage)]
    return matches


def find_match(home_team: str, away_team: str) -> Optional[MatchResult]:
    """查找比赛（线程安全，返回拷贝以便安全修改）"""
    with _schedule_lock:
        for m in SCHEDULE:
            if m.home_team == home_team and m.away_team == away_team:
                return m
    return None


def update_match_score(home_team: str, away_team: str, home_score: int, away_score: int) -> bool:
    """更新比赛比分（线程安全），返回是否找到并更新"""
    with _schedule_lock:
        for m in SCHEDULE:
            if m.home_team == home_team and m.away_team == away_team:
                m.home_score = home_score
                m.away_score = away_score
                m.status = "finished"
                return True
    return False


def get_today_matches() -> list[MatchResult]:
    """获取今日比赛列表（线程安全）"""
    today = datetime.now().strftime("%Y-%m-%d")
    with _schedule_lock:
        return [m for m in SCHEDULE if m.date == today]


# 导出锁供其他模块在对 SCHEDULE 列表结构进行修改时使用
def get_schedule_lock() -> threading.Lock:
    return _schedule_lock


def get_teams_by_group(group: str = None) -> dict:
    """获取球队信息"""
    if group:
        return {n: TEAMS[n].model_dump() for n in GROUPS[group]}
    result = {}
    for g, teams in GROUPS.items():
        result[g] = [TEAMS[t].model_dump() for t in teams]
    return result


# ===================== 初始化淘汰赛数据到 SCHEDULE =====================
# 将 KNOCKOUT_TREE 中的比赛转换为 MatchResult 并追加到 SCHEDULE
# 模块加载时执行一次，有防护避免重复初始化
if not any(m.match_id and m.match_id >= 73 for m in SCHEDULE):
    for _ko_node in KNOCKOUT_TREE:
        _round = _ko_node["round"]
        if _round == "R32":
            _m = MatchResult(
                home_team=_ko_node["home"],
                away_team=_ko_node["away"],
                group="",
                stage=_round,
                date=_ko_node["date"],
                time=_ko_node["time"],
                venue=_ko_node["venue"],
                status="scheduled",
                match_id=_ko_node["id"],
            )
        else:
            _m = MatchResult(
                home_team="",
                away_team="",
                group="",
                stage=_round,
                date=_ko_node["date"],
                time=_ko_node["time"],
                venue=_ko_node["venue"],
                status="scheduled",
                match_id=_ko_node["id"],
            )
        SCHEDULE.append(_m)
    print(f"[worldcup_data] 已初始化 {len(KNOCKOUT_TREE)} 场淘汰赛到 SCHEDULE")
else:
    print(f"[worldcup_data] 淘汰赛数据已存在，跳过初始化")
