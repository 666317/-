"""
RAG 知识库自动更新器
====================
工作机制：
1. 每天比赛全部完结后 → AI生成当日战报，写入动态知识库
2. 每轮小组赛全部完结后 → AI重新分析所有球队，更新球队档案

触发时机：auto_fetcher.py 检测到当天比赛全部完成时调用
"""

import json
import logging
from datetime import datetime
from openai import OpenAI

from config import AI_API_KEY, AI_BASE_URL, AI_MODELS
from worldcup_data import SCHEDULE, get_standings, GROUPS, TEAMS
from rag_knowledge import add_dynamic_entry, get_all_knowledge, _dynamic_knowledge

logger = logging.getLogger("worldcup.rag_updater")

client = OpenAI(api_key=AI_API_KEY, base_url=AI_BASE_URL)
UPDATE_MODEL = AI_MODELS[1] if len(AI_MODELS) > 1 else AI_MODELS[0]  # DeepSeek V3

# 记录已生成的日期战报，避免重复生成
_generated_dates = set()


def _call_ai(system_prompt: str, user_prompt: str) -> str:
    """调用 AI 生成内容"""
    try:
        resp = client.chat.completions.create(
            model=UPDATE_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.5,
            max_tokens=2000,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        logger.error(f"AI 调用失败: {e}")
        return ""


def _get_today_matches() -> list:
    """获取今天的所有比赛"""
    today = datetime.now().strftime("%Y-%m-%d")
    return [m for m in SCHEDULE if m.date == today]


def _all_finished(matches: list) -> bool:
    """检查比赛是否全部完结"""
    return all(m.status == "finished" for m in matches)


def _build_match_summary(matches: list) -> str:
    """构建比赛摘要文本"""
    lines = []
    for m in matches:
        if m.home_score is not None and m.away_score is not None:
            if m.home_score > m.away_score:
                result = f"{m.home_team} 胜"
            elif m.home_score < m.away_score:
                result = f"{m.away_team} 胜"
            else:
                result = "平局"
            lines.append(
                f"{m.group}组: {m.home_team} {m.home_score}-{m.away_score} {m.away_team}（{result}）"
            )
        else:
            lines.append(f"{m.group}组: {m.home_team} vs {m.away_team}（待赛）")
    return "\n".join(lines)


def _build_standings_summary(groups_of_interest: list = None) -> str:
    """构建积分榜摘要（仅包含相关小组）"""
    standings = get_standings()
    lines = []
    for group_name, teams in standings.items():
        if groups_of_interest and group_name not in groups_of_interest:
            continue
        lines.append(f"\n{group_name}组积分榜：")
        for i, t in enumerate(teams):
            lines.append(
                f"  {i+1}. {t['team']} {t['points']}分 "
                f"({t['win']}胜{t['draw']}平{t['loss']}负) "
                f"进球{t['goals_for']} 失球{t['goals_against']} 净胜{t['goal_diff']}"
            )
    return "\n".join(lines)


def generate_daily_recap() -> bool:
    """
    生成今日战报，写入动态知识库
    返回 True 表示成功生成
    """
    today = datetime.now().strftime("%Y-%m-%d")
    today_cn = datetime.now().strftime("%m月%d日")

    # 去重
    if today in _generated_dates:
        logger.info(f"📅 {today} 战报已存在，跳过生成")
        return False

    matches = _get_today_matches()
    if not matches:
        logger.info(f"📅 {today} 无比赛安排")
        return False

    if not _all_finished(matches):
        logger.info(f"📅 {today} 比赛尚未全部完结，跳过生成")
        return False

    # 获取相关小组
    groups = list(set(m.group for m in matches))
    match_text = _build_match_summary(matches)
    standings_text = _build_standings_summary(groups)

    logger.info(f"🤖 正在生成 {today} 战报（{len(matches)} 场比赛）...")

    system_prompt = """你是一位专业的2026世界杯战报撰写记者。请根据提供的比赛结果和积分榜数据，
用中文写一篇简洁专业的每日战报。要求：
1. 标题用「X月X日世界杯战报」
2. 简要概述当天比赛结果（每场一句话）
3. 分析对各小组出线形势的影响
4. 指出表现最出色的球队和球员
5. 全文控制在400字以内，语言简洁有力"""

    user_prompt = f"""请为{today_cn}的世界杯比赛撰写战报。

【今日比赛结果】
{match_text}

【相关小组积分榜】
{standings_text}"""

    content = _call_ai(system_prompt, user_prompt)
    if not content:
        logger.error(f"❌ AI 战报生成失败")
        return False

    doc_id = f"daily_{today}"
    tags = ["每日战报", "战报", "今日", "比赛结果", "回顾", today] + [g for g in groups]
    title = f"{today_cn}世界杯战报"

    add_dynamic_entry(doc_id, tags, title, content)
    _generated_dates.add(today)
    logger.info(f"✅ 每日战报已生成: {today}")
    return True


def generate_team_update(team_name: str, group: str) -> bool:
    """
    用 AI 重新生成某支球队的最新分析
    """
    standings = get_standings()
    group_standings = standings.get(group, [])

    # 找这支球队的比赛结果
    team_matches = [
        m for m in SCHEDULE
        if (m.home_team == team_name or m.away_team == team_name) and m.status == "finished"
    ]

    match_lines = []
    for m in team_matches:
        if m.home_team == team_name:
            score = f"{m.home_score}-{m.away_score}"
            opponent = m.away_team
            home_away = "主"
        else:
            score = f"{m.away_score}-{m.home_score}"
            opponent = m.home_team
            home_away = "客"

        if m.home_score > m.away_score:
            result = "胜" if m.home_team == team_name else "负"
        elif m.home_score < m.away_score:
            result = "负" if m.home_team == team_name else "胜"
        else:
            result = "平"

        match_lines.append(f"{home_away}场 vs {opponent}: {score} ({result})")

    # 找积分信息
    team_standing = next((t for t in group_standings if t['team'] == team_name), None)
    standing_str = ""
    if team_standing:
        standing_str = (
            f"小组排名: {group}组, "
            f"{team_standing['points']}分 "
            f"({team_standing['win']}胜{team_standing['draw']}平{team_standing['loss']}负), "
            f"进{team_standing['goals_for']}球 失{team_standing['goals_against']}球"
        )

    logger.info(f"🤖 正在更新 {team_name} 分析...")

    system_prompt = """你是一位专业的2026世界杯足球分析师。请根据球队的比赛结果和积分情况，
写一份结构化的球队分析报告。要求：
1. 格式：【球队名称】+ 一段概述
2. 分析本届表现（基于实际比赛结果）
3. 评价核心球员发挥
4. 出线前景展望
5. 全文控制在200字以内，客观、专业"""

    user_prompt = f"""请为{team_name}队撰写最新分析。

【本届比赛结果】
{chr(10).join(match_lines) if match_lines else '暂无比赛'}

【当前状态】
{standing_str}"""

    content = _call_ai(system_prompt, user_prompt)
    if not content:
        logger.error(f"❌ {team_name} 分析生成失败")
        return False

    doc_id = f"team_{team_name}_updated"
    tag_map = {
        "team": team_name,
        "group": group,
    }
    tags = [team_name, group, "球队分析", "实时更新", "动态"]

    add_dynamic_entry(doc_id, tags, f"{team_name}队最新分析（截至{datetime.now().strftime('%m月%d日')}）", content)
    logger.info(f"✅ 球队分析已更新: {team_name}")
    return True


def check_and_update():
    """
    检查是否需要更新知识库（被 auto_fetcher 调用）
    - 每天比赛全完结 → 生成当日战报 + 更新参赛球队分析
    """
    global _generated_dates

    try:
        matches = _get_today_matches()
        if not matches:
            return

        if not _all_finished(matches):
            return

        logger.info(f"📚 检测到今日比赛全部完结，开始更新知识库...")

        # 1. 生成每日战报
        generate_daily_recap()

        # 2. 更新今天参赛的球队分析
        updated_teams = set()
        for m in matches:
            for team in [m.home_team, m.away_team]:
                if team not in updated_teams:
                    updated_teams.add(team)
                    group = TEAMS.get(team)
                    if group:
                        generate_team_update(team, group.group)

        logger.info(f"📚 知识库更新完成：战报1份 + {len(updated_teams)}支球队分析")

    except Exception as e:
        logger.error(f"知识库更新异常: {e}", exc_info=True)


def check_round_completion():
    """
    检查小组赛各轮次是否完成
    小组赛赛程：
    - 第1轮: 6月12日～6月18日
    - 第2轮: 6月19日～6月24日
    - 第3轮: 6月25日～6月28日
    """
    rounds = {
        1: ("2026-06-12", "2026-06-18"),
        2: ("2026-06-19", "2026-06-24"),
        3: ("2026-06-25", "2026-06-28"),
    }

    today = datetime.now().strftime("%Y-%m-%d")

    for round_num, (start_date, end_date) in rounds.items():
        round_matches = [
            m for m in SCHEDULE
            if start_date <= m.date <= end_date
        ]
        all_done = all(m.status == "finished" for m in round_matches)

        if all_done and today >= end_date:
            logger.info(f"🏆 第{round_num}轮小组赛已全部完成！")
            # 更新所有球队分析
            for team_name, team_info in TEAMS.items():
                try:
                    generate_team_update(team_name, team_info.group)
                except Exception as e:
                    logger.error(f"更新 {team_name} 失败: {e}")
