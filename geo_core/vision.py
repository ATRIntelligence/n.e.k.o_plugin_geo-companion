from __future__ import annotations

from typing import Any


def build_frame_prompt(
    game: str,
    window_title: str,
    evidence: list[dict[str, Any]] | None = None,
    round_id: str = "unknown",
    current_game_state: str = "unknown",
    force_deep_analysis: bool = False,
) -> str:
    recent = (evidence or [])[-8:]
    prior_lines = []
    for item in recent:
        clue = str(item.get("clue", "")).strip()
        stance = str(item.get("stance", "neutral"))
        candidate = str(item.get("candidate_country", "")).strip()
        if clue:
            prior_lines.append(f"- [{stance}] {clue}" + (f"（候选：{candidate}）" if candidate else ""))
    prior = "\n".join(prior_lines) if prior_lines else "暂无已记录线索。"
    mode = (
        "深度推理模式：请完整复核本回合证据；必要时检索知识库、检查证据网络、处理矛盾并比较候选地区。列明支持证据与反证。只在有实际价值时调用这些工具。"
        if force_deep_analysis else
        "快速观察模式：优先识别界面状态和真正新增的可见事实；只记录新线索（同一截图中的多条线索请一次批量记录）。不要例行读取完整证据网络或比较候选地区；仅在发现重大状态变化、明显矛盾或玩家明确要求时升级为深度推理。深度分析时应列明支持证据与反证。"
    )
    analysis_steps = (
        "若状态为 IN_ROUND：完成完整地理观察，列出客观事实、支持与反对线索、最多 3 个候选地区及待确认点；必要时检索知识库、读取证据网络并比较候选。"
        if force_deep_analysis else
        "若状态为 IN_ROUND：只报告本帧最有价值的 1-3 条新增可见事实；不要重复已有线索，不做完整国家排名。若发现重大矛盾或玩家要求定位，再升级深度分析。"
    )
    return f'''你正在和玩家一起进行地理街景竞猜。当前游戏：{game}；窗口：{window_title}；插件当前回合 ID：{round_id}；插件上次确认的游戏状态：{current_game_state}。
{mode}

首先判断游戏界面状态，只能选择：LOBBY（未开始）、IN_ROUND（正在探索当前题）、ROUND_RESULT（已提交并显示选择地与目标地）、UNKNOWN（无法确定）。
不要仅凭街景内容判断新回合。视角旋转、平移、缩放、进入建筑或转向道路另一侧，都仍可能是同一题。只有看到明确的下一题/新题信号，或足够明确的游戏状态变化时，才判断回合变化。
如果判断状态，请调用 update_game_state 工具报告 state、confidence、game 和 reason。置信度不足时使用 UNKNOWN。不要自行清空记忆。

若状态为 LOBBY：说明尚未开始，不进行国家定位。
若状态为 ROUND_RESULT：提取玩家选择位置、目标位置、距离、得分（仅限画面清楚可读），并指出这是结果复盘，不要把结果界面当作新的街景题。
{analysis_steps}
无论模式如何，都要区分直接观察与推断；同一截图中多条新线索优先通过 record_geo_clue 的 clues 数组一次批量记录。

此前本回合已记录线索（仅供对照，不代表已证实）：
{prior}

只记录真正新发现或得到明显修正的线索。相同视角的重复截图不要重复记录。保持友好自然，但证据标准不能降低。'''
