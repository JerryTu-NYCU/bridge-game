"""Registry for the complete set of skill definitions."""

from types import MappingProxyType

from bridge_game.skills.definition import SkillDefinition, SkillPhase


_CARD_DATA = (
    (1, "世界", 4, "public", SkillPhase.BEFORE_BID, "next_bidder", {}, "next bid turn", "bidding ends"),
    (2, "讓我看看你多大", 2, "public", SkillPhase.BEFORE_PLAY, "other_unplayed_player", {}, "before target play", "trick ends"),
    (3, "讓我看看你多小", 2, "public", SkillPhase.BEFORE_PLAY, "other_unplayed_player", {}, "before target play", "trick ends"),
    (4, "天堂製造", 5, "public", SkillPhase.BEFORE_PLAY, "none", {}, "immediately", "immediate"),
    (5, "ROOM", 2, "public", SkillPhase.BEFORE_PLAY, "all_players", {"count": "integer 1..3"}, "after all secret choices", "trick ends"),
    (6, "六眼", 2, "public", SkillPhase.BEFORE_PLAY, "other_player", {}, "immediately", "trick ends"),
    (7, "脫椅子", 1, "public", SkillPhase.BEFORE_PLAY, "none", {}, "immediately", "round ends"),
    (8, "斤眩封", 1, "public", SkillPhase.BEFORE_PLAY, "two_enemy_players", {}, "immediately", "round ends"),
    (9, "月讀", 1, "public", SkillPhase.BEFORE_PLAY, "other_player", {}, "before target display", "round ends"),
    (10, "怪到積德", 3, "public", SkillPhase.BEFORE_PLAY, "other_player", {}, "immediately", "immediate"),
    (11, "隱者之紫", 2, "public", SkillPhase.BEFORE_PLAY, "card_query", {"card": "card"}, "immediately", "immediate"),
    (12, "誅伏賜死", 3, "public", SkillPhase.BEFORE_PLAY, "other_unplayed_player", {}, "before trick resolve", "trick ends"),
    (13, "我想不到其他功能牌了", 2, "public", SkillPhase.POST_BIDDING, "none", {}, "contract established", "round settlement"),
    (14, "我說的蒜", 2, "trap", SkillPhase.BEFORE_PLAY, "trump_or_no_trump", {"trump": "suit or no_trump"}, "next trick start", "trick ends"),
    (15, "Flash", 1, "trap", SkillPhase.BEFORE_PLAY, "none", {}, "next trick start", "trick ends"),
    (16, "尚書大人可真機靈", 5, "trap", SkillPhase.BEFORE_PLAY, "other_enemy_player", {}, "next trick start", "round cleanup"),
    (17, "光碟 DISC", 3, "trap", SkillPhase.BEFORE_PLAY, "none", {}, "next eligible skill", "round cleanup"),
    (18, "預言家", 3, "trap", SkillPhase.PRE_BIDDING, "contract_prediction", {"level": "integer 1..7", "strain": "strain"}, "bidding ends", "bidding attempt ends"),
    (19, "換我了啦", 2, "trap", SkillPhase.BEFORE_PLAY, "none", {}, "after another player wins two tricks", "round ends"),
    (20, "敗者食塵", 2, "trap", SkillPhase.BEFORE_PLAY, "other_unplayed_player", {}, "after target first play", "trick ends"),
    (21, "別天神", 3, "trap", SkillPhase.BEFORE_PLAY, "lead_suit", {"suit": "suit"}, "next trick lead", "trick ends"),
    (22, "黃金體驗鎮魂曲", 2, "trap", SkillPhase.BEFORE_PLAY, "other_player_and_card", {"player_id": "player", "card": "card"}, "target final card", "trick ends"),
    (23, "偶偶偶", 2, "trap", SkillPhase.BEFORE_PLAY, "none", {}, "trick end", "trick ends"),
    (24, "奇奇奇", 2, "trap", SkillPhase.BEFORE_PLAY, "none", {}, "trick end", "trick ends"),
    (25, "乾坤大挪移", 4, "trap", SkillPhase.BEFORE_PLAY, "other_player", {}, "next trick start", "round cleanup"),
)

_SKILL_DISPLAY_NAMES = MappingProxyType({row[0]: row[1] for row in _CARD_DATA})


def skill_name_for_number(skill_number, fallback="功能牌"):
    """Return the one canonical player-visible name for a skill number."""
    try:
        return _SKILL_DISPLAY_NAMES.get(int(skill_number), fallback)
    except (TypeError, ValueError):
        return fallback

_IMPLEMENTED_EFFECT_SUMMARIES = {
    1: "強制下一位正常叫牌玩家 Pass",
    2: "目標有首引花色時強制打出最大牌，否則嘗試最大王牌",
    3: "目標有首引花色時強制打出最小牌，否則嘗試最小王牌",
    4: "重洗所有玩家尚未出手的普通手牌，保留各自張數",
    5: "四人秘密選牌後，依真實座位順時鐘交換",
    6: "隨機公開目標目前持有的最多三張普通手牌，直到本墩結束",
    7: "取得本輪完整已完成牌海的私人查看權",
    8: "本輪個人加 20 分，兩名敵人取得私人牌海查看權",
    9: "目標本輪剩餘手牌由 Server 亂序顯示",
    10: "從指定玩家的 HELD 功能牌隨機偷取一張",
    11: "查詢一張普通牌目前位於誰手中或本輪牌海",
    12: "本墩只保留使用者與指定目標的贏墩資格",
    13: "本輪個人所得分數乘以 1.25",
    14: "下一墩臨時指定王牌，不改變原合約",
    15: "下一墩將普通手牌遮蔽為白牌並以不透明位置選牌",
    18: "預測本輪最終合約正確時，個人分數乘以 1.25",
    16: "下一墩開始時，與指定敵人交換座位及隊伍",
    17: "秘密抵銷下一個符合條件的其他技能首次生效",
    19: "其他玩家連續贏兩墩後，由持有者取得下一墩首引權",
    20: "目標第一次合法出牌後撤回，必須改出另一張合法牌",
    21: "限制下一墩最終首引者只能打出指定花色",
    23: "下一墩四張最終牌皆為偶數時，個人分數乘以 1.5",
    24: "下一墩四張最終牌皆為奇數時，個人分數乘以 1.5",
    22: "預測命中目標下一墩的最終牌時，排除其贏墩資格",
    25: "下一個墩界或輪末只交換使用者與目標的座位，不交換隊伍",
}


class SkillRegistry:
    def __init__(self, definitions=()):
        by_id = {}
        by_number = {}
        for definition in definitions:
            if definition.skill_id in by_id or definition.skill_number in by_number:
                raise ValueError("Skill IDs and numbers must be unique")
            by_id[definition.skill_id] = definition
            by_number[definition.skill_number] = definition
        self._by_id = MappingProxyType(by_id)
        self._by_number = MappingProxyType(by_number)

    def __len__(self):
        return len(self._by_id)

    def __iter__(self):
        return iter(self.all())

    def get(self, skill_id):
        try:
            return self._by_id[skill_id]
        except KeyError as error:
            raise KeyError(f"Unknown skill_id: {skill_id}") from error

    def by_number(self, skill_number):
        try:
            return self._by_number[int(skill_number)]
        except (KeyError, TypeError, ValueError) as error:
            raise KeyError(f"Unknown skill number: {skill_number}") from error

    def all(self):
        return tuple(self._by_number[number] for number in sorted(self._by_number))

    def to_dict(self):
        return [definition.to_dict() for definition in self.all()]


def build_default_registry():
    return SkillRegistry(
        SkillDefinition(
            skill_id=f"skill_{number:02d}",
            skill_number=number,
            name=name,
            strength=strength,
            public_or_trap=visibility,
            activation_phase=phase.value,
            target_rule=target,
            parameter_schema=parameters,
            trigger_condition=trigger,
            expiry_rule=expiry,
            effect_handler=None,
            implemented=False,
            effect_summary=_IMPLEMENTED_EFFECT_SUMMARIES.get(number, "效果尚未開放"),
        )
        for number, name, strength, visibility, phase, target, parameters, trigger, expiry
        in _CARD_DATA
    )
