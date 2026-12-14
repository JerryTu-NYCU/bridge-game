"""Presentation schemas for the shared GUI skill operation flow.

The schema describes what controls to render; it intentionally contains no
legality or effect logic.  Legality and available values still come from the
authorized PlayerView and final validation remains on the server.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SkillControlSchema:
    number: int
    mode: str
    parameter_keys: tuple[str, ...] = ()


_NO_PARAMETER = (1, 4, 7, 8, 13, 15, 17, 19, 23, 24)
_TARGET = (2, 3, 6, 9, 10, 12, 16, 20, 25)


def build_skill_schema():
    schemas = {number: SkillControlSchema(number, "confirm") for number in _NO_PARAMETER}
    schemas.update({number: SkillControlSchema(number, "target", ("target_player_id",)) for number in _TARGET})
    schemas.update({
        5: SkillControlSchema(5, "quantity", ("count",)),
        11: SkillControlSchema(11, "card", ("card",)),
        14: SkillControlSchema(14, "suit", ("trump",)),
        18: SkillControlSchema(18, "contract", ("level", "strain")),
        21: SkillControlSchema(21, "suit", ("suit",)),
        22: SkillControlSchema(22, "target_card", ("target_player_id", "card")),
    })
    return schemas


SKILL_SCHEMAS = build_skill_schema()


def schema_for(number):
    return SKILL_SCHEMAS.get(int(number), SkillControlSchema(int(number), "unsupported"))
