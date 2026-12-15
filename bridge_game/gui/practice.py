"""Data used by the trusted GUI practice selectors.

The GUI deliberately keeps this catalogue separate from game rules.  Each
entry points at an existing trusted scenario and the server remains the only
component that creates the initial state.
"""

from dataclasses import dataclass

from bridge_game.skills.registry import build_default_registry
from bridge_game.testing.scenarios import SCENARIOS


REPRESENTATIVE_SCENARIOS = {
    1: "scenario_01",
    2: "scenario_02",
    3: "scenario_03",
    4: "scenario_04",
    5: "scenario_05",
    6: "scenario_06",
    7: "scenario_07",
    8: "scenario_08",
    9: "scenario_09",
    10: "scenario_10",
    11: "scenario_11",
    12: "scenario_12",
    13: "scenario_13",
    14: "scenario_14",
    15: "scenario_15",
    16: "scenario_16",
    17: "scenario_17",
    18: "scenario_18",
    19: "scenario_19",
    20: "scenario_20",
    21: "scenario_21",
    22: "scenario_22",
    23: "scenario_23",
    24: "scenario_24",
    25: "scenario_25",
}


_TEST_PURPOSE = {
    1: "在叫牌前讓下一位叫牌者 Pass。",
    2: "指定玩家測試最大合法牌的強制出牌。",
    3: "指定玩家測試最小合法牌的強制出牌。",
    4: "測試剩餘普通手牌的 Server 端原子重洗。",
    5: "測試四人秘密選牌與順時鐘交換。",
    6: "測試公開目標普通牌及資訊權限。",
    7: "先完成墩，再查看本輪私人牌海。",
    8: "測試額外分數及敵方牌海權限。",
    9: "測試持續的 Server 手牌顯示亂序。",
    10: "測試取得目標尚未使用的功能牌。",
    11: "測試私人普通牌位置查詢結果。",
    12: "測試雙人決鬥與贏墩資格。",
    13: "合約成立後測試個人倍率。",
    14: "測試下一墩的臨時王牌。",
    15: "測試下一墩白牌與不透明選牌。",
    16: "測試座位及隊伍交換。",
    17: "安排目標技能並測試 DISC 抵銷。",
    18: "在叫牌前預測最終合約。",
    19: "測試連勝後的首引權轉移。",
    20: "測試撤回第一次出牌並重新出牌。",
    21: "測試下一墩的首引花色限制。",
    22: "預測指定牌並測試贏墩資格排除。",
    23: "以四張偶數最終牌測試倍率。",
    24: "以四張奇數最終牌測試倍率。",
    25: "測試只交換座位、不交換隊伍。",
}


@dataclass(frozen=True)
class PracticeScenario:
    skill_number: int
    scenario_id: str
    name: str
    strength: int
    effect_summary: str
    purpose: str
    operation_hint: str


def practice_scenarios():
    """Return one real, selectable scenario for every registered skill."""
    registry = build_default_registry()
    return tuple(
        PracticeScenario(
            skill_number=definition.skill_number,
            scenario_id=REPRESENTATIVE_SCENARIOS[definition.skill_number],
            name=definition.name,
            strength=definition.strength,
            effect_summary=definition.effect_summary,
            purpose=_TEST_PURPOSE.get(definition.skill_number, "依正式規則完成代表測試。"),
            operation_hint=f"進入 {REPRESENTATIVE_SCENARIOS[definition.skill_number]} 後，依牌桌提示使用 #{definition.skill_number:02d}。",
        )
        for definition in registry.all()
    )


def practice_combinations():
    """Return existing multi-card scenarios that are useful from the GUI."""
    combinations = (
        ("scenario_02_05", "02 讓我看看你多大＋05 ROOM", "強制出牌與秘密交換的組合。"),
        ("scenario_15_05", "15 Flash＋05 ROOM", "Flash 白牌期間的秘密盲選交換。"),
        ("scenario_17_05", "17 DISC＋05 ROOM", "DISC 與 ROOM 的共用取消／交換流程。"),
        ("scenario_18_13", "13＋18 倍率疊加", "預言命中後與合約倍率一同結算。"),
        ("scenario_23_24", "23＋24 不同墩倍率", "偶數與奇數條件在不同墩分別成功。"),
        ("scenario_all_multipliers", "13＋18＋23＋24 全倍率", "四種倍率及 08 加分的完整結算情境。"),
        ("scenario_16_25", "16＋25 座位交換", "兩種座位交換技能的 activation sequence。"),
        ("scenario_22_20", "22＋20 預測與重出", "撤回後以最終確認牌重新判定預測。"),
    )
    return tuple(
        PracticeScenario(
            skill_number=0,
            scenario_id=scenario_id,
            name=name,
            strength=0,
            effect_summary=purpose,
            purpose=purpose,
            operation_hint=f"進入 {scenario_id} 後，依牌桌提示完成組合操作。",
        )
        for scenario_id, name, purpose in combinations
    )


def scenario_catalog():
    """Return the existing trusted scenario IDs for documentation and tests."""
    return tuple(sorted(SCENARIOS))


def scenario_for_skill(skill_number):
    return next(item for item in practice_scenarios() if item.skill_number == int(skill_number))


__all__ = [
    "PracticeScenario",
    "REPRESENTATIVE_SCENARIOS",
    "practice_scenarios",
    "practice_combinations",
    "scenario_catalog",
    "scenario_for_skill",
]
