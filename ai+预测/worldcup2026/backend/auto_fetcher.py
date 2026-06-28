"""
自动比分获取器 v3 — 基于真实 API，零幻觉
===========================================
v3 重构：
- 主数据源: worldcup26.ir 免费 REST API (实时比分，Varzesh3 数据)
- Token 自动管理：注册/登录获取 JWT，84天有效
- 智能差分更新：只更新与本地数据不一致的比分
- 彻底移除不可靠的搜索引擎爬虫（消除 AI 幻觉源）
"""

import re
import time
import json
import logging
import urllib.request
import urllib.parse
import threading
from datetime import datetime, timedelta

from worldcup_data import SCHEDULE, find_match, update_match_score

logger = logging.getLogger("worldcup.auto_fetcher")

# ============================================================
# 配置
# ============================================================
API_BASE = "https://worldcup26.ir"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
POLL_INTERVAL = 300  # 每5分钟检查一次
API_TIMEOUT = 12     # API 请求超时

_running = False
_token = None        # JWT token 缓存
_token_email = None  # 注册用的邮箱

# ============================================================
# 球队名映射: API英文名 → 本地中文名
# ============================================================
TEAM_NAME_MAP = {
    # A组
    "Mexico": "墨西哥", "South Africa": "南非",
    "South Korea": "韩国", "Czech Republic": "捷克",
    # B组
    "Canada": "加拿大", "Bosnia and Herzegovina": "波黑",
    "Switzerland": "瑞士", "Qatar": "卡塔尔",
    # C组
    "Brazil": "巴西", "Morocco": "摩洛哥",
    "Scotland": "苏格兰", "Haiti": "海地",
    # D组
    "United States": "美国", "Paraguay": "巴拉圭",
    "Australia": "澳大利亚", "Turkey": "土耳其",
    # E组
    "Germany": "德国", "Ivory Coast": "科特迪瓦",
    "Ecuador": "厄瓜多尔", "Curaçao": "库拉索",
    # F组
    "Netherlands": "荷兰", "Sweden": "瑞典",
    "Japan": "日本", "Tunisia": "突尼斯",
    # G组
    "Belgium": "比利时", "Iran": "伊朗",
    "New Zealand": "新西兰", "Egypt": "埃及",
    # H组
    "Spain": "西班牙", "Saudi Arabia": "沙特阿拉伯",
    "Uruguay": "乌拉圭", "Cape Verde": "佛得角",
    # I组
    "France": "法国", "Senegal": "塞内加尔",
    "Norway": "挪威", "Iraq": "伊拉克",
    # J组
    "Argentina": "阿根廷", "Algeria": "阿尔及利亚",
    "Austria": "奥地利", "Jordan": "约旦",
    # K组
    "Portugal": "葡萄牙", "Democratic Republic of the Congo": "刚果(金)",
    "Colombia": "哥伦比亚", "Uzbekistan": "乌兹别克斯坦",
    # L组
    "England": "英格兰", "Ghana": "加纳",
    "Panama": "巴拿马", "Croatia": "克罗地亚",
}


def _fetch_json(url: str, headers: dict = None, data: bytes = None,
                timeout: int = API_TIMEOUT) -> dict:
    """获取 JSON 数据（支持 GET 和 POST）"""
    try:
        hdrs = {"User-Agent": USER_AGENT}
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, data=data, headers=hdrs)
        resp = urllib.request.urlopen(req, timeout=timeout)
        return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception as e:
        logger.warning(f"API 请求失败 [{url[:60]}]: {e}")
        return None


def _ensure_token() -> str:
    """获取或刷新 JWT token（缓存84天）"""
    global _token, _token_email
    import random, string

    if _token:
        return _token

    # 生成随机邮箱（每次程序启动注册新账号）
    _token_email = f"autofetcher{random.randint(100000, 999999)}@wb26.local"

    for attempt in range(3):
        try:
            # 先尝试注册（每次启动新邮箱，不存在旧账号）
            reg_data = json.dumps({
                "name": "AutoFetcher",
                "email": _token_email,
                "password": "WB26AutoFetch2026!"
            }).encode()

            reg_resp = _fetch_json(
                f"{API_BASE}/auth/register",
                headers={"Content-Type": "application/json"},
                data=reg_data,
            )

            if reg_resp and "token" in reg_resp:
                _token = reg_resp["token"]
                logger.info("🔐 API 注册成功，获得 token")
                return _token

            # 注册失败（可能已存在），尝试登录
            login_data = json.dumps({
                "email": _token_email,
                "password": "WB26AutoFetch2026!"
            }).encode()

            login_resp = _fetch_json(
                f"{API_BASE}/auth/authenticate",
                headers={"Content-Type": "application/json"},
                data=login_data,
            )

            if login_resp and "token" in login_resp:
                _token = login_resp["token"]
                logger.info("🔐 API 登录成功，获得 token")
                return _token

        except Exception as e:
            logger.warning(f"Token 获取失败 (attempt {attempt+1}/3): {e}")
            time.sleep(2)

    return None


def _api_to_cn_name(api_name: str) -> str:
    """API英文名 → 中文名"""
    return TEAM_NAME_MAP.get(api_name, api_name)


def _find_match_by_names(home_cn: str, away_cn: str):
    """在SCHEDULE中按中文名查找比赛"""
    for m in SCHEDULE:
        if m.home_team == home_cn and m.away_team == away_cn:
            return m
    # 有些比赛可能通过反向匹配
    for m in SCHEDULE:
        if m.home_team == away_cn and m.away_team == home_cn:
            return m
    return None


def _safe_int(val) -> int:
    """安全转整数"""
    try:
        return int(val)
    except (ValueError, TypeError):
        return -1


def fetch_from_api() -> list:
    """
    从 worldcup26.ir API 获取所有比赛数据。
    返回: [(主队中文名, 客队中文名, 主队分, 客队分, 是否已完结), ...]
    """
    token = _ensure_token()
    if not token:
        logger.error("❌ 无法获取 API token，跳过本轮更新")
        return []

    data = _fetch_json(
        f"{API_BASE}/get/games",
        headers={"Authorization": f"Bearer {token}"}
    )
    if not data or "games" not in data:
        logger.warning("⚠️ API 返回数据异常")
        return []

    results = []
    group_finished = 0
    group_in_progress = 0

    for g in data["games"]:
        # 只处理小组赛
        if g.get("type") != "group":
            continue

        home_cn = _api_to_cn_name(g.get("home_team_name_en", ""))
        away_cn = _api_to_cn_name(g.get("away_team_name_en", ""))
        hs = _safe_int(g.get("home_score"))
        aw = _safe_int(g.get("away_score"))
        finished = g.get("finished") == "TRUE"
        time_elapsed = g.get("time_elapsed", "")

        # 跳过比分无效的比赛
        if hs < 0 or aw < 0:
            continue

        # 跳过尚未开始的比赛（无参考价值）
        if time_elapsed == "notstarted":
            continue

        if finished:
            group_finished += 1
        elif time_elapsed and time_elapsed not in ("", "finished"):
            group_in_progress += 1

        results.append((home_cn, away_cn, hs, aw, finished))

    logger.info(
        f"📡 API 返回: {len(results)} 场有数据 "
        f"(已完成 {group_finished}, 进行中 {group_in_progress})"
    )
    return results


def _is_plausible_score(hs: int, aw: int) -> bool:
    """比分合理性检查（防 API 异常值）"""
    # 足球比分基本范围
    if hs < 0 or aw < 0:
        return False
    if hs > 20 or aw > 20:
        return False
    # 极端比分警告（世界杯史上最大分差是 9-0）
    if hs >= 8 or aw >= 8 or (hs + aw) >= 13:
        logger.warning(f"⚠️ 异常大比分: {hs}-{aw}，但仍接受（可能是真实屠杀）")
    return True


def apply_updates(api_results: list) -> int:
    """
    将 API 结果应用到本地 SCHEDULE。
    返回: 实际更新的比赛数
    """
    updated = 0
    skipped_finished = 0
    skipped_same = 0
    not_found = 0

    for home_cn, away_cn, hs, aw, api_finished in api_results:
        if not _is_plausible_score(hs, aw):
            logger.warning(f"🚫 比分不合理: {home_cn} {hs}-{aw} {away_cn}")
            continue

        match = _find_match_by_names(home_cn, away_cn)
        if match is None:
            logger.debug(f"🔍 本地未找到: {home_cn} vs {away_cn}")
            not_found += 1
            continue

        # 已完结且比分一致 → 跳过
        if match.status == "finished":
            if match.home_score == hs and match.away_score == aw:
                skipped_same += 1
                continue
            else:
                # 本地 finished 但比分与 API 不同 → 警告不覆盖
                # （可能是 API 延迟或错误，保守处理）
                logger.warning(
                    f"⚠️ 比分冲突: {home_cn} (本地 {match.home_score}-{match.away_score}, "
                    f"API {hs}-{aw})，保留本地数据"
                )
                skipped_finished += 1
                continue

        # 更新比分
        if update_match_score(home_cn, away_cn, hs, aw):
            logger.info(f"✅ 更新: {home_cn} {hs}-{aw} {away_cn}")
            updated += 1

    if updated > 0 or not_found > 0:
        logger.info(
            f"📊 本轮统计: 更新 {updated}, 已跳过 {skipped_same}, "
            f"冲突保护 {skipped_finished}, 未匹配 {not_found}"
        )

    return updated


def manual_fetch() -> dict:
    """
    手动触发一次获取，返回详细信息（供调试/测试用）。
    """
    results = fetch_from_api()
    if not results:
        return {"success": False, "message": "API 无数据", "updated": 0}

    updated = apply_updates(results)
    return {
        "success": True,
        "message": f"API 返回 {len(results)} 场，更新 {updated} 场",
        "total": len(results),
        "updated": updated,
    }


# ============================================================
# 自动循环
# ============================================================
def auto_fetch_loop(interval: int = POLL_INTERVAL):
    """自动获取循环（后台线程）"""
    global _running
    _running = True
    logger.info(f"🔄 自动比分获取器 v3 启动 (基于 worldcup26.ir API, 每{interval}秒)")

    fail_count = 0

    while _running:
        try:
            results = fetch_from_api()
            if results:
                fail_count = 0
                updated = apply_updates(results)

                if updated > 0:
                    # 比分有更新 → 触发知识库刷新
                    try:
                        from rag_updater import check_and_update as rag_check
                        rag_check()
                    except Exception:
                        pass
            else:
                fail_count += 1
                if fail_count <= 3:
                    logger.warning(f"API 无数据 (连续 {fail_count} 次)")
                if fail_count > 10:
                    logger.error(f"API 连续失败 {fail_count} 次，将在下次重试")

        except Exception as e:
            logger.error(f"自动获取异常: {e}", exc_info=True)

        # 分段等待，支持快速停止
        for _ in range(interval):
            if not _running:
                break
            time.sleep(1)


def start_auto_fetcher(interval: int = POLL_INTERVAL):
    """启动后台自动获取线程"""
    thread = threading.Thread(
        target=auto_fetch_loop, args=(interval,),
        daemon=True, name="score-fetcher"
    )
    thread.start()
    logger.info(f"🚀 比分获取线程已启动 (interval={interval}s)")
    return thread


def stop_auto_fetcher():
    """停止自动获取"""
    global _running
    _running = False
    logger.info("🛑 自动比分获取器已停止")
