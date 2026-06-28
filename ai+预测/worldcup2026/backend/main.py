"""
2026美加墨世界杯预测系统 - FastAPI后端（优化版）
=================================================
核心优化：
1. ✅ 统一错误响应格式
2. ✅ 请求日志记录
3. ✅ 新增球队详情/统计数据接口
4. ✅ 更好的路由组织
5. ✅ 优雅启动提示
"""

import os
import sys
import logging
import threading
from pathlib import Path
from datetime import datetime, timedelta

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exception_handlers import http_exception_handler
from contextlib import asynccontextmanager

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import HOST, PORT, AI_MODEL
from security import SecurityMiddleware, validate_prediction_input
from worldcup_data import (
    get_standings, get_schedule, get_teams_by_group,
    get_knockout_bracket, update_knockout_match,
    GROUPS, TEAMS, SCHEDULE, Team,
    find_match, update_match_score, get_today_matches, get_schedule_lock,
)
from ai_service import predict_match, predict_champion, generate_daily_summary
from agent_service import chat_stream_compat, chat_sync_compat
from auto_fetcher import start_auto_fetcher

# ===================== 日志配置 =====================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("worldcup")


# ===================== 应用启动/停止事件 =====================
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("=" * 50)
    logger.info("🌍 2026美加墨世界杯预测系统 启动")
    logger.info(f"📡 http://localhost:{PORT}")
    logger.info(f"🔑 AI模型: {AI_MODEL}")
    logger.info(f"📊 数据: {len(TEAMS)}支球队, {len([m for m in SCHEDULE])}场比赛（小组赛72+淘汰赛32）")
    logger.info("=" * 50)
    # 启动自动比分获取器（每10分钟检查一次）
    start_auto_fetcher(interval=600)
    yield
    logger.info("🛑 服务停止")


app = FastAPI(
    title="2026美加墨世界杯预测系统",
    description="AI驱动的世界杯比赛预测、冠军预测和赛事分析系统",
    version="1.1.0",
    lifespan=lifespan,
)


# ===================== 全局异常处理 =====================

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """捕获所有未处理的异常，返回安全信息（不暴露堆栈）"""
    logger.error(f"未处理异常: {type(exc).__name__}: {str(exc)[:100]}")
    return JSONResponse(
        status_code=500,
        content={"detail": {"message": "服务器内部错误", "code": "INTERNAL_ERROR"}},
    )

# ===================== CORS =====================
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
    max_age=3600,
)

# ===================== 安全中间件 =====================
app.add_middleware(SecurityMiddleware)

# ===================== 静态文件 =====================
STATIC_DIR = Path(__file__).parent.parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ===================== 统一响应辅助函数 =====================

def ok(data=None, message="success"):
    """成功响应"""
    return {"success": True, "data": data, "message": message, "timestamp": datetime.now().isoformat()}


def fail(message: str, code: str = "ERROR", status: int = 400):
    """错误响应"""
    raise HTTPException(status_code=status, detail={"message": message, "code": code})


# ===================== 首页 =====================

@app.get("/")
async def root():
    index_path = STATIC_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {"message": "2026美加墨世界杯预测系统"}


# ===================== 数据接口 =====================

@app.get("/api/standings")
async def api_standings():
    """获取所有小组积分榜"""
    return ok(data=get_standings())


@app.get("/api/standings/{group}")
async def api_standings_group(group: str):
    """获取指定小组积分榜"""
    group = group.upper()
    if group not in GROUPS:
        fail(f"无效的小组: {group}", "INVALID_GROUP", 404)
    data = get_standings()
    if group not in data:
        fail(f"{group}组暂无数据", "NO_DATA", 404)
    return ok(data={group: data[group]})


@app.get("/api/schedule")
async def api_schedule(group: str = None, date: str = None):
    """获取赛程，支持按小组和日期筛选"""
    matches = get_schedule(group, date)
    return ok(data=matches)


@app.get("/api/schedule/today")
async def api_schedule_today():
    """获取今天所有比赛"""
    today = datetime.now().strftime("%Y-%m-%d")
    matches = get_schedule(date=today)
    return ok(data=matches)


@app.get("/api/teams")
async def api_teams(group: str = None):
    """获取球队信息"""
    return ok(data=get_teams_by_group(group))


@app.get("/api/teams/{team_name}")
async def api_team_detail(team_name: str):
    """获取单个球队详情"""
    team = TEAMS.get(team_name)
    if not team:
        fail(f"未知球队: {team_name}", "TEAM_NOT_FOUND", 404)
    return ok(data=team.model_dump())


@app.get("/api/groups")
async def api_groups():
    """获取所有分组信息"""
    result = {}
    for g, teams in GROUPS.items():
        result[g] = [{"name": t, "flag": TEAMS[t].flag, "name_en": TEAMS[t].name_en} for t in teams]
    return ok(data=result)


@app.get("/api/knockout")
async def api_knockout_bracket():
    """获取淘汰赛晋级图（实时计算）"""
    bracket = get_knockout_bracket()
    return ok(data={"bracket": bracket, "total_matches": len(bracket)})


@app.post("/api/knockout/update")
async def api_update_knockout_match(request: Request):
    """更新淘汰赛比分（管理接口）"""
    import json
    try:
        body = await request.json()
    except Exception:
        fail("请求体解析失败", "INVALID_JSON", 400)
    match_id = body.get("match_id")
    home_score = body.get("home_score")
    away_score = body.get("away_score")
    if match_id is None or home_score is None or away_score is None:
        fail("缺少参数: match_id, home_score, away_score", "MISSING_PARAM", 400)
    ok = update_knockout_match(int(match_id), int(home_score), int(away_score))
    if ok:
        return ok(msg=f"淘汰赛 {match_id} 比分已更新")
    else:
        fail(f"淘汰赛 {match_id} 未找到或已更新失败", "UPDATE_FAILED", 400)


@app.get("/api/live/matches")
async def api_live_matches():
    """获取实时比赛状态（今天 + 过去7天未完结的比赛）"""
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    current_minutes = now.hour * 60 + now.minute

    # 收集今天 + 过去7天内未完结的比赛（包含淘汰赛）
    seven_days_ago = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    relevant_matches = [m for m in SCHEDULE
                        if m.date >= seven_days_ago and m.date <= today]

    live = []
    finished = []
    upcoming = []
    past = []  # 已过比赛时间但仍未更新结果的比赛

    for m in relevant_matches:
        parts = m.time.split(":")
        match_minutes = int(parts[0]) * 60 + int(parts[1])
        is_today = (m.date == today)

        if m.status == "finished":
            finished.append(m.model_dump())
        elif is_today and match_minutes <= current_minutes <= match_minutes + 125:
            elapsed = current_minutes - match_minutes
            half = "上半场" if elapsed < 48 else ("下半场" if elapsed < 95 else "伤停补时")
            live.append({
                **m.model_dump(),
                "live_minute": f"{min(elapsed, 90)}'",
                "live_half": half,
                "live_status": f"⚡ 进行中 {half} {min(elapsed, 90)}'",
            })
        elif is_today and current_minutes > match_minutes + 125:
            # 今天的比赛，已超时但仍未完结 → 结果待更新
            past.append({
                **m.model_dump(),
                "past_reason": "已过比赛时间，结果待更新"
            })
        elif not is_today and m.date < today:
            # 历史日期的比赛，仍未完结 → 结果缺失
            past.append({
                **m.model_dump(),
                "past_reason": f"{m.date} 比赛结果缺失，待更新"
            })
        else:
            upcoming.append(m.model_dump())

    return ok(data={
        "live": live, "finished": finished, "upcoming": upcoming,
        "past": past, "date": today
    })


# ===================== 今日比赛完成检测 + 全自动更新 =====================

_today_summary_cache = {"summary": None, "date": None, "generated": False}
_today_updated = {"date": None, "predictions": False, "champion": False, "all_done": False}

def _auto_update_all(today: str) -> dict:
    """
    当天比赛全部完成后，自动执行全套更新：
    1. ✅ 更新赛程状态（数据层已实时）
    2. ✅ 更新积分榜（get_standings()动态计算）
    3. ✅ 对所有已完结比赛做AI预测并缓存
    4. ✅ 更新冠军预测
    5. ✅ 生成今日总结
    """
    from ai_service import predict_match, predict_champion, _prediction_cache
    import time

    lock = get_schedule_lock()
    with lock:
        today_matches = [m for m in SCHEDULE if m.date == today and m.status == "finished"]
    results = []

    logger.info(f"🚀 今日{len(today_matches)}场比赛全部完结，开始全自动更新...")

    # === 1. 对所有已完结比赛进行AI预测（预热缓存） ===
    logger.info(f"🔮 开始批量预测 {len(today_matches)} 场已完结比赛...")
    for m in today_matches:
        try:
            # 如果已有缓存则跳过
            cache_key = f"{m.home_team}|{m.away_team}"
            if cache_key not in _prediction_cache:
                result = predict_match(m.home_team, m.away_team)
                results.append({
                    "home": m.home_team, "away": m.away_team,
                    "score": f"{m.home_score}-{m.away_score}",
                    "predicted": "error" not in result,
                })
                logger.info(f"  ✅ {m.home_team} vs {m.away_team} 预测完成")
        except Exception as e:
            logger.warning(f"  ⚠️ {m.home_team} vs {m.away_team} 预测失败: {e}")

    # === 2. 更新冠军预测（刷新缓存） ===
    try:
        champion_result = predict_champion()
        champion_ok = "error" not in champion_result
        logger.info(f"{'✅' if champion_ok else '❌'} 冠军预测{'更新完成' if champion_ok else '更新失败'}")
    except Exception as e:
        champion_ok = False
        logger.warning(f"❌ 冠军预测更新失败: {e}")

    # === 3. 生成今日总结 ===
    try:
        summary_result = generate_daily_summary()
        _today_summary_cache["summary"] = summary_result
        _today_summary_cache["date"] = today
        _today_summary_cache["generated"] = True
        logger.info("✅ 今日总结已自动生成")
    except Exception as e:
        logger.warning(f"❌ 今日总结生成失败: {e}")

    _today_updated.update({
        "date": today,
        "predictions": True,
        "champion": champion_ok,
        "all_done": True,
        "_running": False,
    })

    return {
        "match_predictions": len([r for r in results if r.get("predicted")]),
        "champion_updated": champion_ok,
        "summary_generated": _today_summary_cache["generated"],
    }


@app.get("/api/summary/today/status")
async def api_summary_today_status():
    """检测当天比赛是否全部完成，自动触发全套更新"""
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")

    lock = get_schedule_lock()
    with lock:
        today_matches = [m for m in SCHEDULE if m.date == today]
    total = len(today_matches)
    finished_count = sum(1 for m in today_matches if m.status == "finished")
    all_done = total > 0 and finished_count == total

    update_status = {"predictions_done": False, "champion_done": False, "summary_ready": False}

    if all_done:
        # 检查是否已经处理过今天的更新
        if _today_updated["date"] != today and _today_updated.get("_running") != True:
            # 标记为"正在运行"，防止并发重复触发
            _today_updated["_running"] = True
            _today_updated["date"] = today  # 先占位，防止等待期间被重复触发
            # 放到独立线程执行，避免阻塞事件循环
            import threading
            t = threading.Thread(target=_auto_update_all, args=(today,), daemon=True)
            t.start()
        elif _today_updated.get("_running"):
            update_status = {"predictions_done": False, "champion_done": False, "summary_ready": False, "note": "更新进行中..."}
        else:
            update_status = {
                "predictions_done": _today_updated["predictions"],
                "champion_done": _today_updated["champion"],
                "summary_ready": _today_summary_cache.get("generated", False),
            }

    return ok(data={
        "date": today,
        "total_matches": total,
        "finished_matches": finished_count,
        "all_complete": all_done,
        "update_status": update_status,
        "summary_generated": _today_summary_cache.get("generated", False) and _today_summary_cache.get("date") == today,
    })



@app.post("/api/summary/today")
async def api_summary_today():
    """获取今日比赛AI总结（优先返回自动生成的缓存）"""
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")

    if _today_summary_cache["generated"] and _today_summary_cache["date"] == today:
        logger.info("📋 返回自动生成的今日总结（缓存）")
        return ok(data=_today_summary_cache["summary"], message="今日总结（自动生成）")

    # 否则手动生成
    logger.info("📊 手动触发今日总结...")
    result = generate_daily_summary()
    _today_summary_cache["summary"] = result
    _today_summary_cache["date"] = today
    _today_summary_cache["generated"] = True
    return ok(data=result, message="今日总结已生成")


# ===================== 比赛结果更新接口 =====================

ADMIN_API_KEY = os.environ.get("ADMIN_API_KEY", "worldcup2026_admin")
def _check_admin(request: Request) -> bool:
    """验证管理员身份"""
    auth = request.headers.get("Authorization", "")
    return auth == f"Bearer {ADMIN_API_KEY}"

@app.post("/api/match/update")
async def api_match_update(request: Request):
    """更新比赛结果（CSRF保护已由中间件处理）"""
    try:
        data = await request.json()
    except Exception:
        fail("无效的请求数据", "INVALID_JSON")

    home_team = (data.get("home_team") or "").strip()
    away_team = (data.get("away_team") or "").strip()
    home_score = data.get("home_score")
    away_score = data.get("away_score")
    
    if not home_team or not away_team:
        fail("缺少主队或客队", "MISSING_FIELDS")
    if home_score is None or away_score is None:
        fail("缺少比分", "MISSING_SCORE")
    if not isinstance(home_score, int) or not isinstance(away_score, int):
        fail("比分必须为整数", "INVALID_SCORE")
    if home_score < 0 or away_score < 0:
        fail("比分不能为负数", "INVALID_SCORE")
    if home_score > 20 or away_score > 20:
        fail("比分过大", "INVALID_SCORE")
    
    # 查找比赛并更新（线程安全）
    found = update_match_score(home_team, away_team, home_score, away_score)
    
    if not found:
        fail(f"未找到比赛: {home_team} vs {away_team}", "MATCH_NOT_FOUND")
    
    logger.info(f"📝 更新比赛结果: {home_team} {home_score}-{away_score} {away_team}")
    return ok(data={"home_team": home_team, "away_team": away_team, "home_score": home_score, "away_score": away_score}, message=f"✅ {home_team} {home_score}-{away_score} {away_team}")


# ===================== AI预测接口 =====================

@app.post("/api/predict/match")
async def api_predict_match(request: Request):
    """AI单场预测（AI失败时返回200+error信息，不抛500）"""
    try:
        data = await request.json()
    except Exception:
        fail("无效的请求数据", "INVALID_JSON")

    if not isinstance(data, dict):
        fail("请求数据格式错误", "INVALID_DATA")

    valid, msg = validate_prediction_input(data)
    if not valid:
        fail(msg, "INVALID_INPUT")

    home = data.get("home_team", "").strip()
    away = data.get("away_team", "").strip()

    # 白名单验证：只允许已知球队名
    from worldcup_data import TEAMS
    if home not in TEAMS:
        fail(f"未知球队: {home}", "INVALID_TEAM")
    if away not in TEAMS:
        fail(f"未知球队: {away}", "INVALID_TEAM")

    logger.info(f"🔮 预测请求: {home} VS {away}")

    # 预测结果：全面异常保护，确保永不返回500
    try:
        result = predict_match(home, away)
    except Exception as pred_err:
        logger.error(f"⛔ predict_match抛出未捕获异常: {type(pred_err).__name__}: {str(pred_err)[:200]}")
        result = {
            "error": f"预测服务暂时不可用: {str(pred_err)[:100]}",
            "home_team": home, "away_team": away,
        }
    if "error" in result:
        # 不再返回500！改为返回200 + 错误信息，前端根据error字段显示提示
        logger.warning(f"⚠️ AI预测失败但返回正常响应: {result.get('error', 'unknown')[:100]}")
        return ok(data=result, message=f"AI预测暂时不可用，已返回基础分析")

    return ok(data=result, message=f"{home} VS {away} 预测完成")


@app.post("/api/predict/champion")
async def api_predict_champion():
    """AI冠军预测（AI失败时返回200+error）"""
    logger.info("🏆 冠军预测请求")
    result = predict_champion()
    if "error" in result:
        logger.warning(f"⚠️ 冠军AI预测失败但返回正常响应: {result.get('error', 'unknown')[:100]}")
        return ok(data=result, message="AI冠军预测暂时不可用")
    return ok(data=result, message="冠军预测完成")


# ===================== AI问答（流式） =====================

@app.post("/api/chat")
async def api_chat(request: Request):
    """AI问答（非流式，简单场景用）"""
    try:
        data = await request.json()
    except Exception:
        fail("无效的请求数据", "INVALID_JSON")

    question = (data.get("question") or "").strip()
    history = data.get("history")

    if not question:
        fail("请输入问题", "EMPTY_QUESTION")
    if len(question) > 500:
        fail("问题过长（最多500字）", "QUESTION_TOO_LONG")

    # 限制history大小，防止滥用
    if history and isinstance(history, list) and len(history) > 50:
        history = history[-50:]

    logger.info(f"💬 问答: {question[:60]}...")
    result = chat_sync_compat(question, history)
    if result["error"]:
        fail(result["error"], "CHAT_FAILED", 500)

    return ok(data={"answer": result["answer"]})


@app.post("/api/chat/stream")
async def api_chat_stream(request: Request):
    """AI问答（流式SSE输出，实时显示）"""
    try:
        data = await request.json()
    except Exception:
        fail("无效的请求数据", "INVALID_JSON")

    question = (data.get("question") or "").strip()
    history = data.get("history")
    web_search = data.get("web_search", False)
    deep_thinking = data.get("deep_thinking", False)

    if not question:
        fail("请输入问题", "EMPTY_QUESTION")
    if len(question) > 500:
        fail("问题过长（最多500字）", "QUESTION_TOO_LONG")

    logger.info(f"💬 流式问答: {question[:60]}... (联网:{web_search}, 深度:{deep_thinking})")

    async def event_generator():
        try:
            async for token in chat_stream_compat(question, history, web_search, deep_thinking):
                # SSE格式：data: content\n\n
                escaped = token.replace("\n", "\\n").replace("\r", "\\r")
                yield f"data: {escaped}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            yield f"data: ⚠️ 发生错误: {str(e)}\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


# ===================== 额外AI接口 =====================

@app.post("/api/predict/match/batch")
async def api_predict_batch(request: Request):
    """批量预测当天未进行的比赛"""
    try:
        data = await request.json()
    except Exception:
        pass

    # 如果用户指定了比赛列表
    if data and isinstance(data, dict) and "matches" in data:
        match_list = data["matches"]
    else:
        # 否则预测今天所有未进行的比赛
        today = datetime.now().strftime("%Y-%m-%d")
        match_list = [
            {"home": m.home_team, "away": m.away_team}
            for m in SCHEDULE if m.date == today and m.status == "scheduled"
        ]

    if not match_list:
        return ok(data={"predictions": [], "count": 0}, message="没有需要预测的比赛")

    results = []
    for match in match_list:
        home = match.get("home", "")
        away = match.get("away", "")
        if home and away:
            try:
                r = predict_match(home, away)
                results.append(r)
            except Exception as e:
                results.append({"home_team": home, "away_team": away, "error": str(e)})

    return ok(data={"predictions": results, "count": len(results)})


# ===================== 安全/系统接口 =====================

@app.get("/api/security/log")
async def api_security_log(request: Request):
    """获取安全日志（简单鉴权：仅允许内网访问）"""
    from security import attack_log, _is_internal

    client_ip = request.client.host if request.client else "unknown"
    if not _is_internal(client_ip):
        raise HTTPException(status_code=403, detail={"message": "无权访问", "code": "FORBIDDEN"})

    # 脱敏处理：隐藏IP末尾
    sanitized = []
    for entry in attack_log[-50:]:
        e = dict(entry)
        ip_parts = e.get("ip", "").split(".")
        if len(ip_parts) == 4:
            e["ip"] = f"{ip_parts[0]}.{ip_parts[1]}.*.*"
        sanitized.append(e)

    return ok(data={"attack_log": sanitized})


@app.get("/api/stats")
async def api_stats():
    """系统统计"""
    finished_matches = [m for m in SCHEDULE if m.status == "finished"]
    upcoming = [m for m in SCHEDULE if m.status == "scheduled"]

    return ok(data={
        "total_teams": len(TEAMS),
        "total_groups": len(GROUPS),
        "total_matches": len(SCHEDULE),
        "finished_matches": len(finished_matches),
        "upcoming_matches": len(upcoming),
        "ai_model": AI_MODEL,
        "version": "1.1.0",
    })


@app.get("/api/health")
async def health():
    """健康检查"""
    return {
        "status": "ok",
        "timestamp": datetime.now().isoformat(),
        "version": "1.1.0",
        "matches": len(SCHEDULE),
        "teams": len(TEAMS),
    }


# ===================== 启动入口 =====================

if __name__ == "__main__":
    import uvicorn
    logger.info(f"🚀 启动服务: http://{HOST if HOST != '0.0.0.0' else 'localhost'}:{PORT}")
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")
