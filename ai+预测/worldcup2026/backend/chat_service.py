"""
AI聊天助手 - 智能问答/流式输出
================================
支持流式SSE输出，上下文感知世界杯数据
优化策略：
1. ✅ 流式输出 - 逐字返回，前端即时显示
2. ✅ 问答缓存 - 相同问题3分钟内快速响应
3. ✅ 智能模型选择 - 数据查询用Qwen72B（准），创意问答用DeepSeek（快）
4. ✅ 预构建上下文 - 注入实时积分榜/赛程
5. ✅ 并发控制 - 控制AI调用并发数
6. ✅ 联网搜索 - Bing搜索增强（仅对非数据类问题有效）
7. ✅ 深度思考 - 详细推理模式
8. ✅ 数据绝对优先系统 - 本地数据 > 联网搜索结果 > 训练知识
9. ✅ 智能问答路由 - 根据问题类型自动强化数据引用
"""

import json
import time
import hashlib
import logging
import re
import asyncio
from datetime import datetime, timedelta
from typing import AsyncGenerator
from urllib.parse import quote

from openai import OpenAI
from config import AI_API_KEY, AI_BASE_URL, AI_MODEL, AI_MODELS

from worldcup_data import get_standings, GROUPS, TEAMS, SCHEDULE
from rag_knowledge import rag_retrieve

logger = logging.getLogger("worldcup.chat")

client = OpenAI(api_key=AI_API_KEY, base_url=AI_BASE_URL)

# 模型配置
FAST_MODEL = AI_MODELS[1] if len(AI_MODELS) > 1 else AI_MODELS[0]  # DeepSeek V3
DEEP_MODEL = AI_MODELS[0]  # Qwen2.5-72B

# ===================== 问答缓存 =====================
_qa_cache = {}
QA_CACHE_TTL = 180  # 3分钟

# ===================== 并发控制 =====================
_concurrent_count = 0
MAX_CONCURRENT = 3

# ===================== 系统提示词 =====================

SYSTEM_PROMPT = """你是一位2026美加墨世界杯的AI足球专家助手，使用中文回答。

## 🚨 铁律：数据优先级
你必须按照以下优先级回答所有问题：
1. **最高优先级：下方提供的「当前世界杯状态」数据** —— 这是唯一准确的实时数据
2. **次高优先级：下方提供的「RAG知识库」内容** —— 球队背景、球员信息、历史数据等专业知识
3. **再次优先级：你自己的足球训练知识** —— 仅用于补充知识库中没有的信息
4. **最低优先级：联网搜索结果** —— 仅当以上都没有时才参考

> 特别注意：如果下方的数据中有用户要查询的比赛信息，你必须直接使用这些数据，**不得**使用联网搜索结果或训练知识中的数据来替代。即便联网搜索的结果看起来不同，也以下方数据为准。

**绝对禁止的行为：**
- ❌ 不要编造不存在的比赛或比分
- ❌ 不要把不同日期的比赛混在一起
- ❌ 不要修改数据中的球队名称、比分、时间
- ❌ 不要用训练知识覆盖数据中的信息

## 常见问题的回答格式
当你回答特定问题时，用以下格式直接引用数据：

【赛程查询】 → 直接列出该日所有比赛，每场一行
【比分查询】 → 直接给出比分和胜负关系
【积分榜查询】 → 按积分高低列出球队及数据
【球队查询】 → 数据部分引用积分榜，RAG知识库中的球员/战术信息作为补充
【球员查询】 → 优先使用RAG知识库中的球员资料
【分析预测】 → 基于比赛结果、积分数据、RAG知识库的球队历史做综合推理
"""


# ===================== 构建增强型上下文 =====================

def _build_worldcup_context() -> str:
    """构建当前世界杯状态上下文"""
    standings = get_standings()
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    current_time = now.strftime("%H:%M")

    ctx_parts = []
    ctx_parts.append(f"【当前时间】{today} {current_time} (北京时间)")
    ctx_parts.append("")

    # === 今日比赛 ===
    today_matches = [m for m in SCHEDULE if m.date == today]
    finished_today = [m for m in today_matches if m.status == "finished"]
    upcoming_today = [m for m in today_matches if m.status == "scheduled"]

    if today_matches:
        ctx_parts.append(f"【今日比赛 ({today})】共{len(today_matches)}场")
        if finished_today:
            ctx_parts.append("  已结束:")
            for m in finished_today:
                ctx_parts.append(f"    ✅ {m.home_team} {m.home_score}-{m.away_score} {m.away_team} ({m.group}组)")
        if upcoming_today:
            ctx_parts.append("  待进行:")
            for m in upcoming_today:
                ctx_parts.append(f"    ⏳ {m.home_team} VS {m.away_team} ({m.group}组, {m.time})")
        if not finished_today and not upcoming_today:
            ctx_parts.append("  （今日无比赛安排）")
    else:
        ctx_parts.append("【今日比赛】无")
    ctx_parts.append("")

    # === 近期已完赛（前3天） ===
    ctx_parts.append("【近期已完赛】")
    recent_days = []
    for i in range(1, 4):
        day = (now - timedelta(days=i)).strftime("%Y-%m-%d")
        day_matches = [m for m in SCHEDULE if m.date == day and m.status == "finished"]
        if day_matches:
            recent_days.append(day)
            for m in day_matches:
                ctx_parts.append(f"  {day} {m.home_team} {m.home_score}-{m.away_score} {m.away_team} ({m.group}组)")
    if not recent_days:
        ctx_parts.append("  （无）")
    ctx_parts.append("")

    # === 未来赛程预告（后3天） ===
    ctx_parts.append("【未来赛程预告】")
    future_days = []
    for i in range(1, 4):
        day = (now + timedelta(days=i)).strftime("%Y-%m-%d")
        day_matches = [m for m in SCHEDULE if m.date == day]
        if day_matches:
            future_days.append(day)
            for m in day_matches:
                ctx_parts.append(f"  {day} {m.home_team} VS {m.away_team} ({m.group}组, {m.time})")
    if not future_days:
        ctx_parts.append("  （无）")
    ctx_parts.append("")

    # === 完整赛程一览（全72场，紧凑版） ===
    ctx_parts.append("【完整赛程一览】")
    match_dates = sorted(set(m.date for m in SCHEDULE))
    for d in match_dates:
        day_matches = [m for m in SCHEDULE if m.date == d]
        parts = []
        for m in day_matches:
            if m.status == "finished":
                parts.append(f"{m.home_team} {m.home_score}-{m.away_score} {m.away_team}")
            else:
                parts.append(f"{m.home_team} VS {m.away_team}")
        ctx_parts.append(f"  {d}: {' | '.join(parts)}")
    ctx_parts.append("")

    # === 各小组积分榜 ===
    ctx_parts.append("【各小组积分榜】")
    for g in sorted(GROUPS.keys()):
        st = standings.get(g, [])
        if st:
            lines = []
            for i, s in enumerate(st):
                medal = "🥇" if i == 0 else "🥈" if i == 1 else "🥉" if i == 2 else "  "
                lines.append(f"{medal}{s['team']} {s['points']}分 ({s['win']}胜{s['draw']}平{s['loss']}负 进{s['goals_for']}失{s['goals_against']} 净胜球{s['goal_diff']:+d})")
            ctx_parts.append(f"  {g}组: " + " | ".join(lines))
    ctx_parts.append("")

    # === 球队分组一览 ===
    ctx_parts.append("【球队分组一览】")
    for g in sorted(GROUPS.keys()):
        teams_in_group = [t for t in TEAMS.values() if t.group == g]
        names = [f"{t.flag}{t.name}" for t in teams_in_group]
        ctx_parts.append(f"  {g}组: {' '.join(names)}")
    ctx_parts.append("")

    return "\n".join(ctx_parts)


def _get_cache_key(question: str) -> str:
    return hashlib.md5(question.encode()).hexdigest()


# ===================== 联网搜索（谨慎使用） =====================

async def search_web(query: str, max_results: int = 5) -> str:
    """使用 Bing 搜索"""
    try:
        encoded_query = quote(query)
        url = f"https://www.bing.com/search?q={encoded_query}&count=10"
        
        def _do_search():
            import urllib.request
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            })
            resp = urllib.request.urlopen(req, timeout=8)
            return resp.read().decode("utf-8", errors="ignore")
        
        html = await asyncio.to_thread(_do_search)
        results = []
        
        paragraphs = re.findall(r'<p[^>]*>([^<]+)</p>', html)
        for p in paragraphs:
            clean = p.strip()
            if len(clean) > 40 and len(clean) < 500:
                if not any(kw in clean for kw in ['下次搜索', '隐私和 Cookie', '设置', '搜索使用']):
                    clean = clean.replace('&#0183;', '·').replace('&ensp;', ' ').replace('&nbsp;', ' ')
                    results.append(f"• {clean}")
        
        titles = re.findall(r'<h2><a[^>]*href="([^"]*)"[^>]*>(.*?)</a></h2>', html)
        for href, title in titles[:max_results]:
            clean_title = re.sub(r'<[^>]+>', '', title).strip()
            if clean_title:
                results.append(f"📌 {clean_title}")
        
        merged = "\n".join(results[:max_results * 2])
        return merged if merged else ""
            
    except Exception as e:
        logger.warning(f"联网搜索失败: {e}")
        return ""


# ===================== 深度思考提示词 =====================

DEEP_THINKING_PROMPT = """
请使用深度思考模式回答上述问题。遵循以下步骤：

1. **问题分析**: 先理解用户的核心需求和问题背景
2. **信息梳理**: 从下方数据中整理所有相关信息
3. **逻辑推理**: 基于数据和足球知识进行严谨推理
4. **多角度论证**: 从不同角度分析，考虑各种可能性
5. **得出结论**: 基于推理给出明确的答案或预测

在回答中，展示你的推理过程。
"""


# ===================== 问题分类与路由 =====================

def _classify_question(question: str) -> str:
    """对问题进行分类"""
    q = question.lower()
    
    if any(kw in q for kw in ['赛程', '赛程表', '赛程安排', '什么比赛', '比赛安排', '赛程预告']):
        return "schedule"
    if any(kw in q for kw in ['比分', '结果', '谁赢了', '比了', '几比几', '战况', '赛果', '战报', '谁胜', '多少']):
        return "score"
    if any(kw in q for kw in ['积分', '排名', '排行', '积分榜', '小组出线', '晋级', '前几', '第几']):
        return "standings"
    if any(kw in q for kw in ['球员', '球星', '梅西', 'c罗', '姆巴佩', '哈兰德', '维尼修斯', '凯恩', '贝林厄姆', '三笘薰', '久保']):
        return "player"
    if any(kw in q for kw in ['球队', '阵容', '教练', '风格', '打法', '战术', '阵型']):
        return "team"
    if any(kw in q for kw in ['历届', '历史', '冠军', '历史冠军', '几次夺冠', '世界杯历史']):
        return "history"
    if any(kw in q for kw in ['预测', '分析', '对比', '比较', '谁会赢', '夺冠', '概率', '胜算', '能否', '热门']):
        return "analysis"
    return "general"


def _is_data_question(qtype: str) -> bool:
    """判断是否为纯数据查询问题（不需要联网搜索）"""
    return qtype in ("schedule", "score", "standings")


def _needs_rag(qtype: str) -> bool:
    """判断是否需要 RAG 知识库检索"""
    return qtype in ("player", "team", "history", "analysis", "general")


# ===================== 核心问答函数 =====================

async def chat_stream(question: str, history: list = None, web_search: bool = False, deep_thinking: bool = False) -> AsyncGenerator[str, None]:
    """
    AI问答 - 流式输出
    智能处理联网搜索和深度思考模式
    """
    global _concurrent_count

    # === 1. 缓存检查 ===
    cache_key = _get_cache_key(question)
    if cache_key in _qa_cache:
        cached_time, cached_answer = _qa_cache[cache_key]
        if time.time() - cached_time < QA_CACHE_TTL:
            logger.info(f"💬 缓存命中: {question[:30]}...")
            yield cached_answer
            return

    # === 2. 并发控制 ===
    while _concurrent_count >= MAX_CONCURRENT:
        yield "⏳ 系统正忙，请稍候..."
        await asyncio.sleep(0.5)
    
    _concurrent_count += 1
    try:
        # === 3. 问题分析 ===
        qtype = _classify_question(question)
        is_data_q = _is_data_question(qtype)
        use_rag = _needs_rag(qtype)
        
        # 数据类问题（赛程/比分/积分榜）强制使用Qwen72B以保准确
        # 联网搜索对数据类问题反而有害（会引入错误信息），一律禁用
        effective_web_search = web_search and not is_data_q
        
        if is_data_q and web_search:
            logger.info(f"💡 数据类问题自动禁用联网搜索: {qtype}")

        # === 4. RAG 知识库检索 ===
        rag_context = ""
        if use_rag:
            rag_text = rag_retrieve(question, top_k=3, max_chars=2000)
            if rag_text:
                rag_context = "\n\n【RAG知识库检索结果】\n" + rag_text
                logger.info(f"📚 RAG检索命中 {len(rag_text)} 字 (类型:{qtype})")

        # === 5. 联网搜索（仅非数据类问题） ===
        search_context = ""
        if effective_web_search:
            yield "🔍 正在搜索..."
            search_context = await search_web(question)
            if search_context:
                logger.info(f"🌐 搜索到 {len(search_context)} 字")
                search_context = (
                    "\n\n【联网搜索结果】\n" + search_context + 
                    "\n\n注意：如果下方「当前世界杯状态」中已有你需要的信息，请以下方数据为准，忽略搜索结果的同类信息。"
                )

        # === 6. 构建请求 ===
        is_complex = any(kw in question for kw in [
            "预测", "分析", "对比", "比较", "为什么", "如何", "战术",
            "冠军", "晋级", "形势", "评价", "点评", "回顾",
            "深度", "详细", "全面"
        ])
        
        # 数据类问题用Qwen72B（准确），其他问题按复杂程度选模型
        model = DEEP_MODEL if (is_data_q or is_complex or deep_thinking) else FAST_MODEL
        
        context = _build_worldcup_context()
        system_content = SYSTEM_PROMPT + "\n\n当前世界杯状态:\n" + context + rag_context + search_context
        
        if deep_thinking:
            system_content += "\n\n" + DEEP_THINKING_PROMPT
        
        messages = [
            {"role": "system", "content": system_content},
        ]
        if history:
            for h in history[-10:]:
                messages.append(h)
        messages.append({"role": "user", "content": question})

        temp = 0.3 if deep_thinking else 0.5
        max_tok = 4000 if deep_thinking else 2000

        logger.info(f"💬 问答 (模型:{model.split('/')[-1]}, 类型:{qtype}, RAG:{use_rag}, 深度:{deep_thinking}, 联网:{effective_web_search}): {question[:50]}...")

        # === 6. 流式调用 ===
        full_response = ""
        stream = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temp,
            max_tokens=max_tok,
            timeout=30,
            stream=True,
        )

        for chunk in stream:
            if chunk.choices and len(chunk.choices) > 0:
                delta = chunk.choices[0].delta
                if delta and delta.content:
                    content = delta.content
                    full_response += content
                    yield content

        # === 7. 写入缓存 ===
        if full_response:
            _qa_cache[cache_key] = (time.time(), full_response)

    except Exception as e:
        logger.error(f"💬 问答失败: {e}")
        yield f"\n\n⚠️ 抱歉，回答时出现错误: {str(e)}"
    finally:
        _concurrent_count -= 1


def chat_sync(question: str, history: list = None) -> dict:
    """AI问答 - 非流式（后端用）"""
    qtype = _classify_question(question)
    is_data_q = _is_data_question(qtype)
    context = _build_worldcup_context()
    
    system_content = SYSTEM_PROMPT + "\n\n当前世界杯状态:\n" + context
    
    messages = [
        {"role": "system", "content": system_content},
    ]
    if history:
        for h in history[-10:]:
            messages.append(h)
    messages.append({"role": "user", "content": question})

    try:
        resp = client.chat.completions.create(
            model=DEEP_MODEL,
            messages=messages,
            temperature=0.5,
            max_tokens=2000,
            timeout=30,
        )
        answer = resp.choices[0].message.content
        return {"answer": answer, "error": None}
    except Exception as e:
        return {"answer": None, "error": str(e)}
