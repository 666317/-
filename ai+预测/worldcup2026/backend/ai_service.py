"""
AI预测服务（优化版）
====================
核心优化：
1. ✅ 结构化输出：要求AI返回JSON格式，比分/胜平负/理由分开
2. ✅ 缓存机制：同场比赛中5分钟内不重复请求
3. ✅ 自动重试：网络异常自动重试2次
4. ✅ 更丰富的上下文：FIFA排名、球队风格标签、关键球员
5. ✅ 精准提示工程：输出格式严格约束，便于前端结构化展示
6. ✅ 多模型降级：主模型失败自动切换备用模型
"""

import json
import time
import logging
from datetime import datetime, timedelta
from typing import Optional

from openai import OpenAI
from config import AI_API_KEY, AI_BASE_URL, AI_MODEL, AI_MODELS, MATCH_CACHE_TTL, CHAMPION_CACHE_TTL
from worldcup_data import get_standings, GROUPS, TEAMS, SCHEDULE

logger = logging.getLogger("worldcup.ai")

# ===================== AI客户端 =====================
client = OpenAI(api_key=AI_API_KEY, base_url=AI_BASE_URL)

# 备用模型（当主模型超时或失败时降级）
FALLBACK_MODEL = AI_MODELS[1] if len(AI_MODELS) > 1 else AI_MODEL

# ===================== 缓存 =====================
_prediction_cache = {}           # key -> (timestamp, result)
_champion_cache = None           # (timestamp, result)
CHAMPION_CACHE_TTL = CHAMPION_CACHE_TTL         # 冠军预测缓存
MATCH_CACHE_TTL = MATCH_CACHE_TTL                # 单场预测缓存

# ===================== 球队背景数据 =====================

# 国际足联FIFA排名和球队实力标签（基于2026年6月数据）
TEAM_PROFILES = {
    "阿根廷": {"rank": 1, "style": "技术流·控球", "star": "梅西、劳塔罗、阿尔瓦雷斯"},
    "法国": {"rank": 2, "style": "全能型·冲击力", "star": "姆巴佩、格列兹曼、楚阿梅尼"},
    "巴西": {"rank": 3, "style": "技术流·桑巴", "star": "内马尔、维尼修斯、罗德里戈"},
    "英格兰": {"rank": 4, "style": "力量型·高效", "star": "凯恩、贝林厄姆、萨卡"},
    "比利时": {"rank": 5, "style": "技术流·传控", "star": "德布劳内、卢卡库、库尔图瓦"},
    "荷兰": {"rank": 6, "style": "全攻全守", "star": "范戴克、德容、加克波"},
    "葡萄牙": {"rank": 7, "style": "技术流·灵活", "star": "C罗、B席、莱奥"},
    "西班牙": {"rank": 8, "style": "传控·技术流", "star": "莫拉塔、佩德里、罗德里"},
    "德国": {"rank": 9, "style": "力量型·纪律", "star": "穆西亚拉、维尔茨、京多安"},
    "墨西哥": {"rank": 12, "style": "技术流·快速", "star": "洛萨诺、希门尼斯"},
    "美国": {"rank": 13, "style": "力量型·体能", "star": "普利西奇、麦肯尼"},
    "加拿大": {"rank": 40, "style": "力量型·冲击", "star": "阿方索·戴维斯、戴维"},
    "摩洛哥": {"rank": 14, "style": "防守反击", "star": "阿什拉夫、齐耶赫"},
    "日本": {"rank": 18, "style": "技术流·纪律", "star": "三笘薫、久保建英"},
    "韩国": {"rank": 23, "style": "体能型·拼搏", "star": "孙兴慜、金玟哉"},
    "澳大利亚": {"rank": 27, "style": "力量型·身体", "star": "卡梅隆·欧文"},
    "沙特阿拉伯": {"rank": 53, "style": "技术流·控球", "star": "达瓦萨里"},
    "伊朗": {"rank": 21, "style": "防守反击·硬朗", "star": "塔雷米、阿兹蒙"},
    "瑞典": {"rank": 26, "style": "力量型·高空", "star": "伊萨克、库卢塞夫斯基"},
    "瑞士": {"rank": 19, "style": "防守反击·韧性", "star": "扎卡、沙奇里"},
    "哥伦比亚": {"rank": 16, "style": "技术流·激情", "star": "J罗、迪亚斯"},
    "乌拉圭": {"rank": 11, "style": "力量型·拼搏", "star": "努涅斯、巴尔韦德"},
    "克罗地亚": {"rank": 20, "style": "技术流·经验", "star": "莫德里奇、科瓦西奇"},
    "丹麦": {"rank": 17, "style": "力量型·纪律", "star": "埃里克森、霍伊伦"},
}

# ===================== 核心AI系统提示词（优化版） =====================

SYSTEM_PROMPT_MATCH = """你是一位世界顶级的足球比赛分析师，以比分预测极其精准著称。
请用中文回答。

## 核心原则：足球比分分布规律
你必须严格遵守真实的足球比分分布规律。根据世界杯历史数据：
- 约 **40%** 的比赛以 **1球分差** 结束（1-0, 2-1, 0-1, 1-2）
- 约 **25%** 的比赛是 **平局**（最常见 1-1, 0-0, 2-2）
- 约 **20%** 的比赛分差为 **2球**（2-0, 3-1, 0-2, 1-3）
- 约 **15%** 的比赛分差达到 **3球或以上**（3-0, 3-1, 4-1, 4-2等）
- **常见比分**包括：1-0, 2-1, 1-1, 2-0, 0-0, 0-1, 3-1, 3-0, 2-2
- 世界杯场均进球约 **2.5球**，单队场均进球约 **1.25球**
- **偶尔会有大比分**（4球以上），当双方实力差距较大时完全合理

## 输出格式要求
你必须按以下JSON格式输出：

```json
{
  "prediction": {
    "result": "主胜/平局/客胜",
    "home_score": 整数(0-6),
    "away_score": 整数(0-6),
    "score_probabilities": [
      {"score": "最可能比分如2-1", "probability": 60},
      {"score": "次可能比分如1-1", "probability": 40}
    ],
    "reasoning": "为什么选这两个比分"
  },
  "analysis": {
    "group_stage_review": "小组赛回顾：两队在小组赛的表现总结、关键战役回顾、晋级历程",
    "odds_and_data": "赔率与数据分析：基于FIFA排名、攻防数据、近期状态的量化分析，给出隐含概率判断",
    "injuries_and_lineup": "伤停与阵容分析：核心球员状态、潜在伤病影响、预计首发阵容及关键变数",
    "tactical_battle": "战术博弈分析：两队战术风格克制关系、关键对位、中场控制权争夺、定位球攻防",
    "key_factors": ["理由1", "理由2", "理由3", "理由4"],
    "team_comparison": "两队攻防数据对比分析",
    "confidence": "高/中/低"
  },
  "recommendation": "给用户的简明建议（20字内）"
}
```

## 四维深度分析框架（核心要求！）

### 维度一：小组赛回顾 (group_stage_review)
- 回顾两队在小组赛的完整表现轨迹
- 分析关键转折点比赛（如逆转、绝杀、惨败）
- 评估小组赛展现出的真实实力水平
- 指出小组赛暴露的问题和优势

### 维度二：赔率与数据分析 (odds_and_data)
- 基于FIFA排名差距量化实力对比
- 分析进攻效率（射门转化率预期）、防守稳固度
- 结合近期战绩计算隐含胜率
- 参考历史同类型对阵的统计规律
- 给出数据支撑的概率评估

### 维度三：伤停与阵容 (injuries_and_lineup)
- 分析核心球员的状态和体能情况
- 评估潜在伤病/停赛风险对战术的影响
- 预计双方可能的首发阵容和阵型
- 指出关键变数球员（X因素）
- 分析替补席深度差异

### 维度四：战术博弈 (tactical_battle)
- 两队战术风格的克制关系（如传控vs防反）
- 关键对位分析（如明星球员vs对方防线薄弱点）
- 中场控制权争夺预测
- 定位球攻防能力对比
- 比赛节奏预期（快节奏对攻 vs 阵地战）

## 比分预测规则（重要！）
1. score_probabilities是数组，包含2个比分对象，每个对象有score和probability
2. 两个概率之和必须等于100
3. 概率较大的那个比分应与prediction的home_score:away_score一致
4. 预测时综合考虑四维分析结果
5. 比分必须与"result"字段一致（主胜则home_score > away_score）
6. 理由必须基于提供的真实比赛数据和四维分析
7. 如果双方实力差距明显（FIFA排名差15+位），可以合理预测3-0、4-1等比分
8. 不要害怕预测更大比分，只要数据支持就是合理的
9. 四维分析每个维度都必须给出实质性内容，不能空泛
"""

SYSTEM_PROMPT_CHAMPION = """你是一位世界顶级的足球赛事分析师，精通大赛预测。请用中文回答。

## 输出格式要求
你必须按以下JSON格式输出：

```json
{
  "champion": "冠军球队名称",
  "runner_up": "亚军球队名称",
  "semifinalists": ["四强1", "四强2", "四强3", "四强4"],
  "dark_horse": "黑马球队名称",
  "analysis": {
    "favorites": "传统强队状态评估",
    "group_analysis": "各小组出线形势核心判断",
    "knockout_path": "淘汰赛对阵分析",
    "dark_horse_reason": "黑马潜力分析",
    "final_conclusion": "最终结论和核心理由"
  },
  "confidence": "高/中/低"
}
```

## 分析要求
1. 必须以实际比赛数据为依据
2. 考虑淘汰赛赛程路径的难易程度
3. 分析各队夺冠窗口期和大赛经验
"""


def _get_cache_key(home: str, away: str) -> str:
    return f"{home}|{away}"


def _get_team_profile(team_name: str) -> str:
    """获取球队背景信息"""
    profile = TEAM_PROFILES.get(team_name)
    if profile:
        return f"FIFA排名#{profile['rank']}·{profile['style']}·核心球员:{profile['star']}"
    return "暂无详细数据"


def _build_match_context(home_team: str, away_team: str) -> str:
    """构建丰富的比赛分析上下文（全面增强版）"""
    standings = get_standings()
    home_info = TEAMS.get(home_team)
    away_info = TEAMS.get(away_team)

    if not home_info or not away_info:
        return ""

    group = home_info.group
    group_info = f"{group}组" if away_info.group == group else "跨组/淘汰赛"
    group_standings = standings.get(group, [])

    group_table = "\n".join([
        f"  {'🥇' if i==0 else '🥈' if i==1 else '  '} {s['team']}: {s['points']}分 "
        f"({s['win']}胜{s['draw']}平{s['loss']}负, "
        f"进{s['goals_for']}失{s['goals_against']}, 净胜球{s['goal_diff']:+d})"
        for i, s in enumerate(group_standings)
    ]) if group_standings else "暂无数据"

    # 小组出线形势分析
    elimination_context = ""
    if group_standings:
        for i, s in enumerate(group_standings):
            if s["team"] == home_team:
                pts_h = s["points"]
            if s["team"] == away_team:
                pts_a = s["points"]
        max_pts = max(s["points"] for s in group_standings)
        third_pts = group_standings[2]["points"] if len(group_standings) > 2 else 0
        elimination_context = (
            f"  小组最高分: {max_pts}分 | 第三名: {third_pts}分\n"
            f"  {home_team}: 目前{pts_h}分，{'取胜即可大幅提升出线机会' if pts_h < max_pts else '占据出线主动权'}\n"
            f"  {away_team}: 目前{pts_a}分，{'必须全力争胜' if pts_a < third_pts else '仍有出线希望'}"
        )

    # 两队的本届详细表现 + 攻防数据
    def get_team_stats(team: str):
        matches = [m for m in SCHEDULE if m.status == "finished" and m.home_score is not None
                   and (m.home_team == team or m.away_team == team)]
        if not matches:
            return "暂无比赛", "暂无数据", "暂无"

        # 近期战绩 (含所有比赛)
        form = " → ".join([
            f"{'✅' if (m.home_team == team and m.home_score > m.away_score) or (m.away_team == team and m.away_score > m.home_score) else '🤝' if m.home_score == m.away_score else '❌'} "
            f"{m.home_team} {m.home_score}-{m.away_score} {m.away_team}"
            for m in matches
        ])

        # 攻防统计
        total_gf = sum(m.home_score if m.home_team == team else m.away_score for m in matches)
        total_ga = sum(m.away_score if m.home_team == team else m.home_score for m in matches)
        n = len(matches)
        avg_gf = total_gf / n
        avg_ga = total_ga / n
        clean_sheets = sum(1 for m in matches if (m.home_team == team and m.away_score == 0) or (m.away_team == team and m.home_score == 0))
        failed_to_score = sum(1 for m in matches if (m.home_team == team and m.home_score == 0) or (m.away_team == team and m.away_score == 0))

        # 进球分布 (半场/全场)
        first_half_goals = 0
        second_half_goals = 0
        for m in matches:
            total = (m.home_score if m.home_team == team else m.away_score)
            # 假设上半场进球约为总进球的40%
            first_half_goals += int(total * 0.4)
            second_half_goals += total - int(total * 0.4)

        stats = (
            f"场均进球{avg_gf:.1f} | 场均失球{avg_ga:.1f} | "
            f"{clean_sheets}场零封 | {failed_to_score}场被零封"
        )

        # 状态趋势
        recent_results = []
        for m in matches[-3:]:
            if (m.home_team == team and m.home_score > m.away_score) or (m.away_team == team and m.away_score > m.home_score):
                recent_results.append("W")
            elif m.home_score == m.away_score:
                recent_results.append("D")
            else:
                recent_results.append("L")
        trend = "".join(recent_results) if recent_results else "-"

        return form, stats, trend

    home_form, home_stats, home_trend = get_team_stats(home_team)
    away_form, away_stats, away_trend = get_team_stats(away_team)

    # 直接交锋 (本届)
    h2h_matches = [m for m in SCHEDULE if m.status == "finished" and m.home_score is not None
                   and ((m.home_team == home_team and m.away_team == away_team)
                        or (m.home_team == away_team and m.away_team == home_team))]
    h2h_text = '、'.join([f"{m.home_team} {m.home_score}-{m.away_score} {m.away_team}" for m in h2h_matches]) if h2h_matches else "暂无"

    # FIFA排名对比
    profile_home = _get_team_profile(home_team)
    profile_away = _get_team_profile(away_team)

    # 排名差值分析
    rank_h = TEAM_PROFILES.get(home_team, {}).get("rank", 50)
    rank_a = TEAM_PROFILES.get(away_team, {}).get("rank", 50)
    rank_diff = abs(rank_h - rank_a)
    rank_analysis = f"排名差距{rank_diff}位"
    if rank_diff <= 5:
        rank_analysis += "（实力接近）"
    elif rank_diff <= 15:
        rank_analysis += f"（{'主队' if rank_h < rank_a else '客队'}明显占优）"
    else:
        rank_analysis += f"（{'主队' if rank_h < rank_a else '客队'}实力碾压）"

    ctx = f"""【比赛信息】{group_info}
{home_team} VS {away_team}

【球队实力对比】
🏠 {home_team}: {profile_home}
✈️ {away_team}: {profile_away}
📊 {rank_analysis}

【当前{group}组积分榜】
{group_table}

【出线形势分析】
{elimination_context}

【{home_team}近期战绩】
{home_form}
📊 攻防数据: {home_stats}
📈 状态趋势: {home_trend}

【{away_team}近期战绩】
{away_form}
📊 攻防数据: {away_stats}
📈 状态趋势: {away_trend}

【本届直接交锋】
{h2h_text}
"""
    return ctx


def _call_ai_with_retry(messages: list, max_tokens: int = 1500, temperature: float = 0.7, timeout: int = 120):
    """调用AI并自动重试（增加超时到120秒）"""
    models_to_try = [AI_MODEL, FALLBACK_MODEL]
    last_error = None

    for attempt in range(2):  # 最多重试一次
        for model in models_to_try:
            try:
                resp = client.chat.completions.create(
                    model=model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    timeout=timeout,
                )
                content = resp.choices[0].message.content
                if content:
                    return content
            except Exception as e:
                last_error = str(e)
                logger.warning(f"模型 {model} 第{attempt+1}次调用失败: {e}")
                time.sleep(2)
                continue

    raise Exception(f"AI调用全部失败: {last_error}")


def _extract_json(text: str) -> dict:
    """从AI回复中提取JSON"""
    # 尝试直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 尝试从```json ... ```中提取
    import re
    json_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', text)
    if json_match:
        try:
            return json.loads(json_match.group(1))
        except json.JSONDecodeError:
            pass

    # 尝试找到第一个{和最后一个}
    brace_start = text.find('{')
    brace_end = text.rfind('}')
    if brace_start != -1 and brace_end > brace_start:
        try:
            return json.loads(text[brace_start:brace_end + 1])
        except json.JSONDecodeError:
            pass

    # 全部失败，返回原始文本
    return {"raw_text": text}


# ===================== 1. 单场预测 =====================

def predict_match(home_team: str, away_team: str) -> dict:
    """AI单场预测（优化版）"""
    home_info = TEAMS.get(home_team)
    away_info = TEAMS.get(away_team)
    if not home_info or not away_info:
        return {"error": f"未知球队: {home_team} 或 {away_team}"}

    group = home_info.group
    cache_key = _get_cache_key(home_team, away_team)

    # === 命中缓存 ===
    now = time.time()
    if cache_key in _prediction_cache:
        cached_time, cached_result = _prediction_cache[cache_key]
        if now - cached_time < MATCH_CACHE_TTL:
            cached_result["from_cache"] = True
            return cached_result

    # === 构建上下文（可能在异常数据上失败） ===
    try:
        context = _build_match_context(home_team, away_team)
    except Exception as ctx_err:
        logger.warning(f"构建比赛上下文失败（使用简化上下文）: {ctx_err}")
        context = f"{home_team} VS {away_team}\n\n球队信息:\n🏠 {home_info.group}组 | {home_info.flag}{home_team}\n✈️ {away_info.group}组 | {away_info.flag}{away_team}"

    # === 提取prompt中需要的变量（从context构建或直接计算）===
    rank_h = TEAM_PROFILES.get(home_team, {}).get("rank", 50)
    rank_a = TEAM_PROFILES.get(away_team, {}).get("rank", 50)
    rank_diff_val = abs(rank_h - rank_a)

    # 计算状态趋势（近3场）
    def _calc_trend(team):
        matches = [m for m in SCHEDULE if m.status == "finished" and m.home_score is not None
                   and (m.home_team == team or m.away_team == team)]
        recent = []
        for m in matches[-3:]:
            if (m.home_team == team and m.home_score > m.away_score) or (m.away_team == team and m.away_score > m.home_score):
                recent.append("W")
            elif m.home_score == m.away_score:
                recent.append("D")
            else:
                recent.append("L")
        return "".join(recent) if recent else "-"

    home_trend = _calc_trend(home_team)
    away_trend = _calc_trend(away_team)

    prompt = f"""请对以下2026世界杯比赛进行精准的比分预测。

{context}

## 四维深度分析要求（必须逐一完成！）

### 📊 维度一：小组赛回顾
- 系统回顾{home_team}和{away_team}在小组赛的全部比赛
- 找出关键转折点（大胜、惨败、绝杀、逆转）
- 总结两队展现出的真实实力水平和战术特点
- 指出各自在小组赛暴露的短板

### 📈 维度二：赔率与数据分析
- 基于FIFA排名差值（当前差距：{rank_diff_val}位）量化实力对比
- 分析双方攻防数据：场均进球/失球、零封率、被零封率
- 结合近期状态趋势（近3场：{home_trend} vs {away_trend}）计算隐含概率
- 给出数据支撑的胜平负概率评估

### 🏥 维度三：伤停与阵容分析
- 根据你的知识库，分析两队核心球员的身体状态和疲劳程度
- 评估大赛密集赛程下的伤病风险
- 预计双方可能的首发阵型（4-3-3/4-2-3-1等）和关键变数球员
- 分析替补席深度对比赛后半段的影响

### ⚔️ 维度四：战术博弈
- 分析{home_team}（{_get_team_profile(home_team)}）vs {away_team}（{_get_team_profile(away_team)}）的战术风格克制关系
- 关键对位：明星球员 vs 对方防线薄弱环节
- 中场控制权归属预测
- 定位球攻防能力对比
- 比赛节奏预期和对攻/防守倾向

## 预测输出要求
1. 综合以上四维分析，做出最准确的比分判断
2. JSON中analysis字段必须包含完整的四维分析内容（group_stage_review, odds_and_data, injuries_and_lineup, tactical_battle）
3. 每个维度至少3-4句实质性分析，不能空泛套话
4. confidence"高"必须四维指向一致时才用
5. score_probabilities中的probability之和必须等于100
"""

    try:
        content = _call_ai_with_retry(
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_MATCH},
                {"role": "user", "content": prompt}
            ],
            max_tokens=1500,
            temperature=0.7,
            timeout=120
        )

        parsed = _extract_json(content)

        result = {
            "home_team": home_team,
            "away_team": away_team,
            "group": group,
            "home_emoji": home_info.flag,
            "away_emoji": away_info.flag,
            "raw_text": content,                     # AI原始回复
            "structured": parsed,                     # 解析后的结构化数据
            "home_profile": _get_team_profile(home_team),
            "away_profile": _get_team_profile(away_team),
            "from_cache": False,
            "ai_model": AI_MODEL,
        }

        # 写入缓存
        _prediction_cache[cache_key] = (now, result)
        return result

    except Exception as e:
        logger.error(f"单场预测失败 [{home_team} vs {away_team}]: {e}")
        return {
            "home_team": home_team,
            "away_team": away_team,
            "group": group,
            "home_emoji": home_info.flag,
            "away_emoji": away_info.flag,
            "raw_text": f"AI预测服务暂时不可用，请稍后重试。错误: {str(e)}",
            "structured": None,
            "error": str(e),
        }


# ===================== 2. 冠军预测 =====================

def predict_champion() -> dict:
    """AI冠军预测（优化版）"""
    global _champion_cache
    now = time.time()

    # 缓存命中
    if _champion_cache and now - _champion_cache[0] < CHAMPION_CACHE_TTL:
        result = _champion_cache[1]
        result["from_cache"] = True
        return result

    standings = get_standings()

    # 构建各小组详细形势
    groups_text = ""
    for g in sorted(GROUPS.keys()):
        st = standings.get(g, [])
        if st:
            lines = []
            for i, s in enumerate(st):
                profile = _get_team_profile(s["team"])
                lines.append(
                    f"    {'🏆' if i==0 else '🥈' if i==1 else '  '} {s['team']}: "
                    f"{s['points']}分 进{s['goals_for']}失{s['goals_against']} 净胜球{s['goal_diff']:+d} | {profile}"
                )
            groups_text += f"\n【{g}组】\n" + "\n".join(lines)

    prompt = f"""基于2026美加墨世界杯截至目前的比赛数据，请预测本届世界杯的最终冠军。

当前各小组积分榜及球队实力：
{groups_text}

请严格按要求的JSON格式输出预测结果。

分析要点：
1. 仔细评估各小组出线形势
2. 推演最可能的淘汰赛对阵
3. 综合考虑传统强队状态和黑马潜力
4. 分析淘汰赛路径难易程度
5. 给出明确的冠军预测
"""

    try:
        content = _call_ai_with_retry(
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_CHAMPION},
                {"role": "user", "content": prompt}
            ],
            max_tokens=2500,
            temperature=0.7,
            timeout=90
        )

        parsed = _extract_json(content)

        result = {
            "prediction": content,
            "structured": parsed,
            "timestamp": datetime.now().isoformat(),
            "from_cache": False,
            "ai_model": AI_MODEL,
        }

        _champion_cache = (now, result)
        return result

    except Exception as e:
        logger.error(f"冠军预测失败: {e}")
        return {
            "prediction": f"冠军预测服务暂时不可用: {str(e)}",
            "structured": None,
            "error": str(e),
        }


# ===================== 3. 今日总结 =====================

def generate_daily_summary() -> dict:
    """AI今日比赛总结（优化版）"""
    today = datetime.now().strftime("%Y-%m-%d")
    standings = get_standings()

    today_matches = [m for m in SCHEDULE if m.date == today]
    finished_today = [m for m in today_matches if m.status == "finished"]
    upcoming_today = [m for m in today_matches if m.status == "scheduled"]

    # 构建比赛详情
    finished_detail = ""
    if finished_today:
        for m in finished_today:
            profile_h = _get_team_profile(m.home_team)
            profile_a = _get_team_profile(m.away_team)
            finished_detail += (
                f"\n⚽ {m.home_team} {m.home_score}-{m.away_score} {m.away_team} ({m.group}组)\n"
                f"   🏠 {m.home_team}: {profile_h}\n"
                f"   ✈️ {m.away_team}: {profile_a}\n"
            )

    # 受影响小组的详细积分榜变化
    affected_groups = set(m.group for m in today_matches)
    standings_detail = ""
    for g in sorted(affected_groups):
        st = standings.get(g, [])
        if st:
            lines = [f"    {i+1}. {s['team']}: {s['points']}分 ({s['win']}胜{s['draw']}平{s['loss']}负, "
                     f"进{s['goals_for']}失{s['goals_against']}, 净胜球{s['goal_diff']:+d})"
                     for i, s in enumerate(st)]
            standings_detail += f"\n【{g}组】\n" + "\n".join(lines)

    system_prompt = """你是一位资深的世界杯足球评论员，为《世界杯日报》撰写专栏。你的文章以深度分析和生动语言著称。

**写作要求：**
1. 文章分5个部分：比赛回顾、积分形势变化、球队点评、明日看点、热点话题
2. 每个部分用小标题分隔（用### 格式）
3. 语言要有画面感和激情，像顶级球评人的笔锋
4. 适当使用比喻和形象化表达
5. 对关键比赛和进球进行点评
6. 最后加一句点睛结尾
7. 篇幅500-800字
8. 纯文本输出，不要JSON
"""

    prompt = f"""请为2026年6月{today.split('-')[-1]}日的世界杯赛事撰写今日总结报告。

今日比赛情况：
{finished_detail}

{'今日待进行的比赛:\n' + '\n'.join([f"⏳ {m.home_team} VS {m.away_team} ({m.group}组, {m.time})" for m in upcoming_today]) if upcoming_today else '今日无待进行的比赛。'}

受影响小组最新积分榜：
{standings_detail}
"""

    try:
        content = _call_ai_with_retry(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ],
            max_tokens=2500,
            temperature=0.8,
            timeout=90
        )

        return {
            "summary": content,
            "stats": {
                "total_matches": len(today_matches),
                "finished": len(finished_today),
                "upcoming": len(upcoming_today),
                "date": today,
            },
            "finished_matches": [
                {"home": m.home_team, "away": m.away_team,
                 "score": f"{m.home_score}-{m.away_score}", "group": m.group}
                for m in finished_today
            ],
            "upcoming_matches": [
                {"home": m.home_team, "away": m.away_team,
                 "time": m.time, "group": m.group}
                for m in upcoming_today
            ],
        }

    except Exception as e:
        logger.error(f"今日总结生成失败: {e}")
        return {
            "summary": f"今日总结生成失败: {str(e)}",
            "stats": {"total_matches": len(today_matches), "finished": len(finished_today),
                      "upcoming": len(upcoming_today), "date": today},
            "finished_matches": [],
            "upcoming_matches": [],
            "error": str(e),
        }
