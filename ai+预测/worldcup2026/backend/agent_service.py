"""
AI Agent 服务 — 真正的ReAct Agent
===================================
核心区别 vs 普通Q&A：
- 不是 "问题→上下文注入→LLM回答"
- 而是 "问题→LLM思考→自主决定调用哪些工具→观察结果→再思考→给出最终答案"
- 多轮工具调用链，像人一样"先查数据，再分析，再预测"

架构：ReAct (Reasoning + Acting) 循环
1. LLM接收用户问题 + 可用工具列表
2. LLM决定：直接回答 or 调用某个工具
3. 如果调工具 → 执行 → 结果喂给LLM → 回到步骤2
4. 如果直接回答 → 流式返回给用户
"""

import json
import time
import hashlib
import logging
import asyncio
from datetime import datetime, timedelta
from typing import AsyncGenerator, Optional
from urllib.parse import quote
import re

from openai import OpenAI
from config import AI_API_KEY, AI_BASE_URL, AI_MODELS

logger = logging.getLogger("worldcup.agent")

client = OpenAI(api_key=AI_API_KEY, base_url=AI_BASE_URL)

AGENT_MODEL = AI_MODELS[0]  # Qwen2.5-72B，复杂推理能力强
MAX_AGENT_ITERATIONS = 5     # 最多5轮工具调用
AGENT_TIMEOUT = 60           # 单次调用超时


# ===================== 工具定义 =====================

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "query_schedule",
            "description": "查询世界杯赛程。可查全部赛程、指定日期、或指定球队的比赛。返回比赛队伍、时间、比分、状态。需要查某队的比赛时传team参数，查某天比赛时传date参数，两个可同时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {
                        "type": "string",
                        "description": "日期YYYY-MM-DD（如2026-06-24）。不填则返回全部赛程概览"
                    },
                    "team": {
                        "type": "string",
                        "description": "球队名如阿根廷、巴西。只返回该队的比赛"
                    }
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "query_standings",
            "description": "查询世界杯小组积分榜。返回各小组排名、积分、胜平负、进球失球、净胜球。",
            "parameters": {
                "type": "object",
                "properties": {
                    "group": {
                        "type": "string",
                        "description": "小组名（A/B/C/D/E/F/G/H/I/J/K/L）。不填返回全部12组"
                    }
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "predict_match_result",
            "description": "AI预测一场世界杯比赛的比分和胜负。综合考虑FIFA排名、近期战绩、攻防数据、小组形势。对已完结的比赛返回实际比分（不预测）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "home_team": {"type": "string", "description": "主队名称，如巴西"},
                    "away_team": {"type": "string", "description": "客队名称，如德国"}
                },
                "required": ["home_team", "away_team"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "predict_champion_analysis",
            "description": "综合分析预测本届世界杯冠军归属，包括冠军、亚军、四强、黑马球队及详细推理。",
            "parameters": {"type": "object", "properties": {}}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_team_detail",
            "description": "获取一支球队的详细信息：FIFA排名、战术风格、核心球员、近期战绩、攻防数据。",
            "parameters": {
                "type": "object",
                "properties": {
                    "team_name": {"type": "string", "description": "球队名，如阿根廷"}
                },
                "required": ["team_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "rag_knowledge_search",
            "description": "搜索世界杯知识库：球队历史、球员档案（梅西/C罗/姆巴佩等）、历届冠军、战术体系等专业知识。适用于询问球员背景、历史数据、球队风格等非实时数据的问题。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索关键词，如梅西职业生涯、巴西队世界杯历史、德国队战术风格"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "联网搜索最新的世界杯新闻和信息（如最新战况、球员动态、赛事新闻）。仅当本地数据无法满足需求时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索关键词"}
                },
                "required": ["query"]
            }
        }
    }
]


# ===================== Agent系统提示词 =====================

def _build_agent_system_prompt() -> str:
    """动态构建系统提示词，注入当前日期等实时上下文"""
    from datetime import datetime as _dt, timedelta
    now = _dt.now()
    tomorrow = now + timedelta(days=1)
    today_str = now.strftime("%Y-%m-%d")
    tomorrow_str = tomorrow.strftime("%Y-%m-%d")
    today_cn = f"{now.year}年{now.month}月{now.day}日"
    weekday_map = ["一", "二", "三", "四", "五", "六", "日"]
    weekday = weekday_map[now.weekday()]
    time_str = now.strftime("%H:%M")
    
    return f"""你是一位2026美加墨世界杯的AI足球专家，你是一个真正的AI Agent——你可以主动调用工具来获取信息、运行预测、搜索知识，而不是只能凭记忆回答。

## ⏰ 当前权威时间

**现在是 {today_cn}（星期{weekday}）{time_str}（北京时间 UTC+8）**

这是系统注入的实时时间，不是你训练数据中的日期。你必须严格按此时间判断：
- 用户说"今天" → 日期 = {today_str}
- 用户说"明天" → 日期 = {tomorrow_str}
- 用户说"现在比分"/"当前比赛" → 查询 {today_str} 的比赛
- 用户问"现在几点" → 回答 {today_cn} {time_str}

**绝对禁止使用你训练数据中的任何日期！一切以这里提供的当前时间为准！**

## 你的能力

你可以使用以下工具来完成任务：

| 工具 | 用途 | 何时使用 |
|------|------|---------|
| query_schedule | 查赛程/比分 | 用户问"今天有什么比赛""XX队下一场打谁""XX比赛几比几" |
| query_standings | 查积分榜 | 用户问"XX组排名""积分榜""出线形势" |
| predict_match_result | AI比分预测 | 用户问"XX vs XX谁会赢""预测XX对XX" |
| predict_champion_analysis | 冠军预测 | 用户问"谁最可能夺冠""冠军分析" |
| get_team_detail | 球队详情 | 用户问"XX队实力怎么样""XX队核心球员" |
| rag_knowledge_search | 知识库检索 | 用户问球员背景、历史数据、战术风格等专业知识 |
| web_search | 联网搜索 | 本地数据不够用时，搜最新新闻动态 |

## 工作原则

1. **先查再答**：涉及比赛数据、积分、球队信息的问题，先调用对应工具获取准确数据，再回答。不要凭记忆猜测。
2. **多步推理铁律**：遇到预测/分析类问题，必须执行完整的工具调用链，不能只做第一步就回答：
   - "XX下一场打谁？能赢吗？" → ① query_schedule查对手 → ② predict_match_result预测 → ③ 综合回答
   - "分析各组出线形势" → ① query_standings查积分 → ② 需要的话get_team_detail查关键队 → ③ 分析回答
   - "XX队和YY队谁的夺冠希望大" → ① get_team_detail查两队 → ② predict_champion_analysis查整体形势 → ③ 对比回答
3. **数据分析优先**：如果工具返回了实时数据，必须基于数据回答，不要凭空编造
4. **联网搜索克制**：优先用本地工具（赛程/积分榜/知识库），只有确实需要最新新闻时才联网
5. **直接答复**：如果问题不需要工具（如"世界杯是什么""足球规则"），直接基于知识回答

## 输出风格

- 用中文，有温度，像懂球的朋友聊天
- 引用数据时标注来源（如"根据最新积分榜""AI预测显示"）
- 回答结构清晰，但不要生硬地列点
- 可以适当使用emoji增加亲和力

现在开始。记住：你是一个能主动查数据、做预测、搜知识的AI Agent，不要只用记忆回答！"""


# ===================== 工具实现 =====================

def _exec_query_schedule(date: str = None, team: str = None) -> str:
    """查询赛程，支持按日期和球队过滤"""
    from worldcup_data import SCHEDULE
    
    now = datetime.now()
    matches = list(SCHEDULE)
    
    # 按日期过滤
    if date:
        matches = [m for m in matches if m.date == date]
    
    # 按球队过滤
    if team:
        matches = [m for m in matches if m.home_team == team or m.away_team == team]
    
    if not matches:
        desc = f"{date} " if date else ""
        desc += f"{team}的" if team else ""
        return f"{desc}暂无比赛安排。"
    
    if team:
        # 球队视角
        lines = [f"{team}的赛程（共{len(matches)}场）："]
        for m in matches:
            opponent = m.away_team if m.home_team == team else m.home_team
            is_home = "主场" if m.home_team == team else "客场"
            if m.status == "finished" and m.home_score is not None:
                result = "胜" if (m.home_team == team and m.home_score > m.away_score) or (m.away_team == team and m.away_score > m.home_score) else "平" if m.home_score == m.away_score else "负"
                lines.append(f"  {'✅' if result == '胜' else '🤝' if result == '平' else '❌'} {m.date} {m.time} {is_home} vs {opponent} ({m.group}组) {m.home_score}-{m.away_score} {result} - 已完结")
            elif m.status == "finished":
                lines.append(f"  ⏰ {m.date} {m.time} {is_home} vs {opponent} ({m.group}组) - 已结束，比分待更新")
            else:
                lines.append(f"  ⏳ {m.date} {m.time} {is_home} vs {opponent} ({m.group}组) - 待开始")
        return "\n".join(lines)
    
    if date:
        # 某日全部比赛
        lines = [f"{date} 共有 {len(matches)} 场比赛："]
        for m in matches:
            if m.status == "finished" and m.home_score is not None:
                lines.append(f"  {'✅' if m.home_score > m.away_score else '🤝' if m.home_score == m.away_score else '❌'} {m.home_team} {m.home_score}-{m.away_score} {m.away_team} ({m.group}组) - 已完结")
            elif m.status == "finished":
                lines.append(f"  ⏰ {m.home_team} VS {m.away_team} ({m.group}组, {m.time}) - 已结束，比分待更新")
            else:
                lines.append(f"  ⏳ {m.home_team} VS {m.away_team} ({m.group}组, {m.time}) - 待开始")
        return "\n".join(lines)
    
    # 返回概览
    dates = sorted(set(m.date for m in SCHEDULE))
    total = len(SCHEDULE)
    finished = sum(1 for m in SCHEDULE if m.status == "finished")
    
    lines = [f"世界杯共 {total} 场比赛（小组赛72场），已完结 {finished} 场。"]
    lines.append("")
    
    today = now.strftime("%Y-%m-%d")
    for d in dates:
        day_matches = [m for m in SCHEDULE if m.date == d]
        finished_count = sum(1 for m in day_matches if m.status == "finished")
        marker = " ← 今天" if d == today else ""
        lines.append(f"  {d}：{len(day_matches)}场，已完结{finished_count}场{marker}")
    
    return "\n".join(lines)


def _exec_query_standings(group: str = None) -> str:
    """查询积分榜"""
    from worldcup_data import get_standings, GROUPS
    
    standings = get_standings()
    
    if group:
        group = group.upper()
        st = standings.get(group, [])
        if not st:
            return f"{group}组暂无积分数据。"
        
        lines = [f"{group}组积分榜：", ""]
        lines.append(f"  {'排名':<4} {'球队':<10} {'场':<4} {'胜':<4} {'平':<4} {'负':<4} {'进':<4} {'失':<4} {'净胜':<6} {'积分':<4}")
        for i, s in enumerate(st):
            lines.append(
                f"  {i+1:<4} {s['team']:<10} {s['matches']:<4} {s['win']:<4} {s['draw']:<4} "
                f"{s['loss']:<4} {s['goals_for']:<4} {s['goals_against']:<4} "
                f"{s['goal_diff']:+d}{'':<4} {s['points']:<4}"
            )
        return "\n".join(lines)
    
    # 全部12组
    lines = ["小组赛积分榜总览：", ""]
    for g in sorted(GROUPS.keys()):
        st = standings.get(g, [])
        if st:
            top2 = [f"{s['team']}({s['points']}分)" for s in st[:2]]
            lines.append(f"  {g}组: {' | '.join(top2)}")
        else:
            lines.append(f"  {g}组: 暂无数据")
    
    return "\n".join(lines)


def _exec_predict_match(home_team: str, away_team: str) -> str:
    """预测比赛"""
    from ai_service import predict_match
    from worldcup_data import TEAMS, SCHEDULE
    
    result = predict_match(home_team, away_team)
    
    if result.get("error"):
        return f"预测失败：{result['error']}"
    
    # 检查是否已完赛
    match = None
    for m in SCHEDULE:
        if m.home_team == home_team and m.away_team == away_team and m.status == "finished" and m.home_score is not None:
            match = m
            break
    
    if match:
        return (
            f"这场比赛已完结，最终比分：{home_team} {match.home_score}-{match.away_score} {away_team}。\n\n"
            f"如需了解两队详细分析或预测下一场比赛，请告诉我。"
        )
    
    structured = result.get("structured", {})
    if not structured or "prediction" not in structured:
        return result.get("raw_text", "预测结果解析失败")
    
    pred = structured.get("prediction", {})
    analysis = structured.get("analysis", {})
    
    lines = [
        f"AI预测：{home_team} VS {away_team}",
        f"",
        f"预测结果：{pred.get('result', '未知')}",
        f"预测比分：{home_team} {pred.get('home_score', '?')} - {pred.get('away_score', '?')} {away_team}",
        f"置信度：{analysis.get('confidence', '中')}",
        f"",
        f"分析理由：",
    ]
    
    for i, factor in enumerate(analysis.get("key_factors", []), 1):
        lines.append(f"  {i}. {factor}")
    
    if analysis.get("team_comparison"):
        lines.append(f"")
        lines.append(f"实力对比：{analysis['team_comparison']}")
    
    if structured.get("recommendation"):
        lines.append(f"")
        lines.append(f"建议：{structured['recommendation']}")
    
    return "\n".join(lines)


def _exec_predict_champion() -> str:
    """冠军预测"""
    from ai_service import predict_champion
    
    result = predict_champion()
    
    if result.get("error"):
        return f"冠军预测失败：{result['error']}"
    
    structured = result.get("structured", {})
    if not structured:
        return result.get("prediction", "预测结果解析失败")
    
    lines = [
        f"冠军预测分析",
        f"",
        f"预测冠军：{structured.get('champion', '未知')}",
        f"预测亚军：{structured.get('runner_up', '未知')}",
        f"四强球队：{', '.join(structured.get('semifinalists', ['未知']))}",
        f"黑马球队：{structured.get('dark_horse', '未知')}",
        f"置信度：{structured.get('confidence', '中')}",
    ]
    
    analysis = structured.get("analysis", {})
    if analysis.get("favorites"):
        lines.extend(["", f"强队评估：{analysis['favorites']}"])
    if analysis.get("final_conclusion"):
        lines.extend(["", f"结论：{analysis['final_conclusion']}"])
    
    return "\n".join(lines)


def _exec_get_team_detail(team_name: str) -> str:
    """球队详情"""
    from ai_service import TEAM_PROFILES, _get_team_profile, _build_match_context
    from worldcup_data import TEAMS, get_standings, GROUPS
    
    team = TEAMS.get(team_name)
    if not team:
        return f"未找到球队「{team_name}」。请检查名称是否正确。"
    
    profile = TEAM_PROFILES.get(team_name, {})
    standings = get_standings()
    group_st = standings.get(team.group, [])
    
    team_standing = None
    for s in group_st:
        if s["team"] == team_name:
            team_standing = s
            break
    
    lines = [
        f"球队详情：{team.flag} {team.name}",
        f"",
        f"所属小组：{team.group}组",
    ]
    
    if profile:
        lines.append(f"FIFA排名：#{profile.get('rank', '?')}")
        lines.append(f"战术风格：{profile.get('style', '未知')}")
        lines.append(f"核心球员：{profile.get('star', '未知')}")
    
    if team_standing:
        lines.extend([
            f"",
            f"小组赛表现：",
            f"  积分：{team_standing['points']}分",
            f"  战绩：{team_standing['win']}胜 {team_standing['draw']}平 {team_standing['loss']}负",
            f"  进球：{team_standing['goals_for']} | 失球：{team_standing['goals_against']} | 净胜球：{team_standing['goal_diff']:+d}",
        ])
        
        # 小组排名
        rank = next((i + 1 for i, s in enumerate(group_st) if s["team"] == team_name), None)
        if rank:
            lines.append(f"  小组排名：第{rank}名/{len(group_st)}队")
    
    lines.append(f"")
    lines.append(f"{team.group}组积分榜：")
    for i, s in enumerate(group_st):
        marker = " ←" if s["team"] == team_name else ""
        lines.append(f"  {i+1}. {s['team']} {s['points']}分 ({s['win']}胜{s['draw']}平{s['loss']}负){marker}")
    
    return "\n".join(lines)


def _exec_rag_search(query: str) -> str:
    """RAG知识库检索"""
    from rag_knowledge import rag_retrieve
    
    result = rag_retrieve(query, top_k=3, max_chars=1500)
    if not result:
        return "知识库中未找到相关信息。"
    
    return "知识库检索结果：\n" + result


async def _exec_web_search(query: str) -> str:
    """联网搜索"""
    try:
        encoded_query = quote(query)
        url = f"https://www.bing.com/search?q={encoded_query}&count=10"
        
        def _do_search():
            import urllib.request
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            })
            resp = urllib.request.urlopen(req, timeout=8)
            return resp.read().decode("utf-8", errors="ignore")
        
        html = await asyncio.to_thread(_do_search)
        results = []
        
        paragraphs = re.findall(r'<p[^>]*>([^<]+)</p>', html)
        for p in paragraphs:
            clean = p.strip()
            if len(clean) > 40 and len(clean) < 300:
                if not any(kw in clean for kw in ['隐私', 'Cookie', '设置']):
                    results.append(f"  · {clean}")
        
        if results:
            return "联网搜索结果：\n" + "\n".join(results[:10])
        return "联网搜索未找到相关结果。"
        
    except Exception as e:
        return f"联网搜索失败：{e}"


# 工具分发表
TOOL_HANDLERS = {
    "query_schedule": lambda args: _exec_query_schedule(args.get("date"), args.get("team")),
    "query_standings": lambda args: _exec_query_standings(args.get("group")),
    "predict_match_result": lambda args: _exec_predict_match(args["home_team"], args["away_team"]),
    "predict_champion_analysis": lambda args: _exec_predict_champion(),
    "get_team_detail": lambda args: _exec_get_team_detail(args["team_name"]),
    "rag_knowledge_search": lambda args: _exec_rag_search(args["query"]),
    "web_search": lambda args: None,  # 异步，特殊处理
}


# ===================== Agent核心循环 =====================

async def agent_chat_stream(
    question: str,
    history: list = None,
) -> AsyncGenerator[str, None]:
    """
    Agent流式对话核心
    使用ReAct模式：思考 → 行动 → 观察 → 思考...
    
    Yields:
        状态消息和最终答案的token流
    """
    messages = [
        {"role": "system", "content": _build_agent_system_prompt()},
    ]
    
    if history:
        for h in history[-20:]:  # 最近20条
            messages.append(h)
    
    messages.append({"role": "user", "content": question})
    
    iteration = 0
    tool_calls_log = []  # 记录所有工具调用
    
    while iteration < MAX_AGENT_ITERATIONS:
        iteration += 1
        
        try:
            # 调用LLM（非流式，因为需要判断是否有tool_calls）
            resp = client.chat.completions.create(
                model=AGENT_MODEL,
                messages=messages,
                tools=TOOLS,
                tool_choice="auto",
                temperature=0.5,
                max_tokens=2000,
                timeout=AGENT_TIMEOUT,
            )
            
            choice = resp.choices[0]
            msg = choice.message
            
            # === 情况1：LLM决定调用工具 ===
            if msg.tool_calls and len(msg.tool_calls) > 0:
                # 记录助手的tool_call消息
                messages.append({
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            }
                        }
                        for tc in msg.tool_calls
                    ]
                })
                
                # 执行每个工具调用
                for tc in msg.tool_calls:
                    tool_name = tc.function.name
                    tool_args = json.loads(tc.function.arguments)
                    
                    tool_display_names = {
                        "query_schedule": "查询赛程",
                        "query_standings": "查询积分榜",
                        "predict_match_result": "AI预测比赛",
                        "predict_champion_analysis": "冠军预测分析",
                        "get_team_detail": "获取球队详情",
                        "rag_knowledge_search": "搜索知识库",
                        "web_search": "联网搜索",
                    }
                    
                    display = tool_display_names.get(tool_name, tool_name)
                    
                    if tool_name == "predict_match_result":
                        yield f"\n[AGENT_STATUS]🤖 正在{display}：{tool_args.get('home_team','')} vs {tool_args.get('away_team','')}...[/AGENT_STATUS]\n"
                    elif tool_name == "query_schedule" and tool_args.get("date"):
                        yield f"\n[AGENT_STATUS]📅 正在查询 {tool_args['date']} 赛程...[/AGENT_STATUS]\n"
                    elif tool_name == "get_team_detail":
                        yield f"\n[AGENT_STATUS]🔍 正在查询「{tool_args.get('team_name','')}」详情...[/AGENT_STATUS]\n"
                    else:
                        yield f"\n[AGENT_STATUS]⚡ 正在{display}...[/AGENT_STATUS]\n"
                    
                    try:
                        if tool_name == "web_search":
                            tool_result = await _exec_web_search(tool_args.get("query", ""))
                        else:
                            handler = TOOL_HANDLERS.get(tool_name)
                            if handler:
                                tool_result = handler(tool_args)
                            else:
                                tool_result = f"未知工具：{tool_name}"
                    except Exception as e:
                        tool_result = f"工具调用失败：{str(e)}"
                    
                    tool_calls_log.append({
                        "tool": tool_name,
                        "args": tool_args,
                        "result_len": len(tool_result) if tool_result else 0,
                    })
                    
                    # 工具结果太长则截断
                    if len(tool_result) > 3000:
                        tool_result = tool_result[:3000] + "\n...（结果已截断）"
                    
                    # 将工具结果加入对话
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": tool_result,
                    })
                    
                    logger.info(f"🔧 Agent工具调用 #{iteration}: {tool_name}({json.dumps(tool_args, ensure_ascii=False)}) → {len(tool_result)}字")
                
                # 继续下一轮，让LLM处理工具结果
                continue
            
            # === 情况2：LLM直接回答 ===
            if msg.content:
                # 分析模式：非流式先拿到完整回答
                full_answer = msg.content
                
                # 完成，显示答案
                yield full_answer
                
                logger.info(f"✅ Agent完成（{iteration}轮，{len(tool_calls_log)}次工具调用）: {question[:40]}...")
                return
            
            # === 情况3：空响应 ===
            yield "抱歉，我暂时无法回答这个问题，请换个方式提问试试。"
            return
            
        except Exception as e:
            logger.error(f"Agent循环错误（第{iteration}轮）: {e}")
            yield f"\n⚠️ 处理出错：{str(e)}"
            return
    
    # 超过最大迭代次数
    yield "\n\n⚠️ 思考轮次过多，请简化问题或尝试换个方式提问。"


# ===================== 向下兼容辅助函数 =====================

# 缓存
_cache = {}
CACHE_TTL = 180


def _get_cache_key(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()


async def chat_stream_compat(
    question: str, 
    history: list = None,
    web_search: bool = False,
    deep_thinking: bool = False,
) -> AsyncGenerator[str, None]:
    """
    兼容旧接口的流式输出
    包装agent_chat_stream，加上缓存和参数透传
    """
    # 缓存
    cache_key = _get_cache_key(question)
    if cache_key in _cache:
        cached_time, cached_answer = _cache[cache_key]
        if time.time() - cached_time < CACHE_TTL:
            yield cached_answer
            return
    
    full_answer = ""
    
    # 如果用户明确开启了联网搜索或深度思考，注入提示
    actual_question = question
    if web_search and deep_thinking:
        actual_question = f"请联网搜索最新信息并结合深度分析回答：{question}"
    elif web_search:
        actual_question = f"请联网搜索最新信息回答：{question}"
    elif deep_thinking:
        actual_question = f"请深度分析并详细回答：{question}"
    
    async for token in agent_chat_stream(actual_question, history):
        full_answer += token
        yield token
    
    # 写入缓存
    if full_answer and len(full_answer) > 20:
        _cache[cache_key] = (time.time(), full_answer)


def chat_sync_compat(question: str, history: list = None) -> dict:
    """兼容旧接口的非流式回答"""
    import asyncio
    
    async def _run():
        result = ""
        async for token in agent_chat_stream(question, history):
            result += token
        return result
    
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # 在已有事件循环中
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(asyncio.run, _run())
                answer = future.result(timeout=60)
        else:
            answer = asyncio.run(_run())
        
        return {"answer": answer, "error": None}
    except Exception as e:
        return {"answer": None, "error": str(e)}
