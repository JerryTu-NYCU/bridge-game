"""Central ownership and conservation ledger for all 27 physical cards."""

import random

from bridge_game.skills.instance import SkillInstance, SkillLocation
from bridge_game.skills.registry import build_default_registry


class SkillPool:
    INSTANCE_COUNTS = {13: 3}

    def __init__(self, registry=None, random_source=None):
        self.registry = registry or build_default_registry()
        self.random = random_source or random
        self.instances = {}
        for definition in self.registry:
            count = self.INSTANCE_COUNTS.get(definition.skill_number, 1)
            for index in range(1, count + 1):
                instance_id = f"skill_{definition.skill_number:02d}_{index}"
                self.instances[instance_id] = SkillInstance(instance_id, definition)
        self.assert_conservation()

    @property
    def total_count(self):
        return len(self.instances)

    @property
    def all_instances(self):
        return tuple(self.instances.values())

    def get(self, instance_id):
        try:
            return self.instances[instance_id]
        except KeyError as error:
            raise ValueError(f"Unknown skill instance: {instance_id}") from error

    def ids_at(self, location):
        location = SkillLocation(location)
        return tuple(
            instance_id
            for instance_id, instance in self.instances.items()
            if instance.location == location
        )

    def available_count(self):
        return len(self.ids_at(SkillLocation.POOL))

    def assert_integrity(self):
        return self.assert_conservation()

    def reserve_reward(self, round_number):
        if not 1 <= round_number <= 4:
            raise ValueError("round_number must be between 1 and 4")
        if round_number == 4:
            return None
        candidates = list(self.ids_at(SkillLocation.POOL))
        if not candidates:
            raise ValueError("Skill pool is empty; cannot reserve reward")
        instance_id = self.random.choice(candidates)
        self._move(instance_id, SkillLocation.REWARD, reward_round=round_number)
        return instance_id

    def draw_candidates(self, player_ids, cards_per_player=3):
        player_ids = tuple(player_ids)
        if not player_ids or len(set(player_ids)) != len(player_ids):
            raise ValueError("Candidate participants must be unique")
        if cards_per_player < 1:
            raise ValueError("cards_per_player must be positive")
        count = len(player_ids) * cards_per_player
        available = list(self.ids_at(SkillLocation.POOL))
        if len(available) < count:
            raise ValueError(
                f"Not enough skill cards for candidates: need {count}, have {len(available)}"
            )
        selected = None
        for _ in range(100):
            shuffled = list(available)
            self.random.shuffle(shuffled)
            candidate = shuffled[:count]
            duplicate_13 = any(
                len(
                    {
                        self.get(instance_id).skill_number
                        for instance_id in candidate[
                            index * cards_per_player:(index + 1) * cards_per_player
                        ]
                    }
                ) < cards_per_player
                and any(
                    self.get(instance_id).skill_number == 13
                    for instance_id in candidate[
                        index * cards_per_player:(index + 1) * cards_per_player
                    ]
                )
                for index in range(len(player_ids))
            )
            if not duplicate_13:
                selected = candidate
                break
        if selected is None:
            selected = shuffled[:count]
        offers = {}
        for index, player_id in enumerate(player_ids):
            player_cards = selected[
                index * cards_per_player:(index + 1) * cards_per_player
            ]
            offers[player_id] = tuple(player_cards)
            for instance_id in player_cards:
                self._move(
                    instance_id,
                    SkillLocation.OFFER,
                    offer_player_id=player_id,
                )
        self.assert_conservation()
        return offers

    def finalize_selections(self, selections):
        selections = dict(selections)
        offer_players = {
            instance.offer_player_id
            for instance in self.instances.values()
            if instance.location == SkillLocation.OFFER
        }
        if offer_players != set(selections):
            raise ValueError("Selections must be submitted by every offer participant")
        selected_ids = []
        for player_id, instance_id in selections.items():
            instance = self.get(instance_id)
            if instance.location != SkillLocation.OFFER:
                raise ValueError("Selected skill is not an active candidate")
            if instance.offer_player_id != player_id:
                raise ValueError("Player cannot select another player's candidate")
            selected_ids.append(instance_id)
        if len(set(selected_ids)) != len(selected_ids):
            raise ValueError("A physical skill instance cannot be selected twice")

        for instance in self.instances.values():
            if instance.location != SkillLocation.OFFER:
                continue
            if instance.instance_id in selected_ids:
                self._move(
                    instance.instance_id,
                    SkillLocation.HELD,
                    owner_player_id=instance.offer_player_id,
                )
            else:
                self._move(instance.instance_id, SkillLocation.POOL)
        self.assert_conservation()
        return dict(selections)

    def claim_reward(self, player_id, instance_id=None):
        rewards = [
            instance
            for instance in self.instances.values()
            if instance.location == SkillLocation.REWARD
        ]
        if instance_id is not None:
            rewards = [instance for instance in rewards if instance.instance_id == instance_id]
        if len(rewards) != 1:
            raise ValueError("Exactly one reward must be available to claim")
        instance = rewards[0]
        self._move(instance.instance_id, SkillLocation.HELD, owner_player_id=player_id)
        self.assert_conservation()
        return instance.instance_id

    def return_rewards(self):
        returned = []
        for instance in tuple(self.instances.values()):
            if instance.location == SkillLocation.REWARD:
                returned.append(instance.instance_id)
                self._move(instance.instance_id, SkillLocation.POOL)
        self.assert_conservation()
        return tuple(returned)

    def held_ids(self, player_id):
        return tuple(
            instance_id
            for instance_id, instance in self.instances.items()
            if instance.location == SkillLocation.HELD
            and instance.owner_player_id == player_id
        )

    def active_ids(self, player_id=None):
        return tuple(
            instance_id
            for instance_id, instance in self.instances.items()
            if instance.location == SkillLocation.ACTIVE
            and (player_id is None or instance.owner_player_id == player_id)
        )

    def activate(self, player_id, instance_id, effect_id):
        instance = self.get(instance_id)
        if instance.location != SkillLocation.HELD or instance.owner_player_id != player_id:
            raise ValueError("Only an owned HELD skill can be activated")
        self._move(
            instance_id,
            SkillLocation.ACTIVE,
            owner_player_id=player_id,
            active_effect_id=effect_id,
        )
        self.assert_conservation()
        return instance

    def return_active(self, instance_id):
        instance = self.get(instance_id)
        if instance.location != SkillLocation.ACTIVE:
            raise ValueError("Only an ACTIVE skill can be returned to the pool")
        self._move(instance_id, SkillLocation.POOL)
        self.assert_conservation()

    def transfer_held(self, from_player_id, to_player_id, instance_id):
        instance = self.get(instance_id)
        if instance.location != SkillLocation.HELD or instance.owner_player_id != from_player_id:
            raise ValueError("Only the current holder can transfer a HELD skill")
        if from_player_id == to_player_id:
            raise ValueError("Skill must transfer to a different player")
        instance.owner_player_id = to_player_id
        self.assert_conservation()

    def assert_conservation(self):
        if len(self.instances) != 27:
            raise AssertionError("Skill pool must contain exactly 27 instances")
        if len(set(self.instances)) != 27:
            raise AssertionError("Skill instance IDs must be unique")
        numbers = {
            number: 0
            for number in range(1, 26)
        }
        for instance in self.instances.values():
            numbers[instance.skill_number] += 1
            if instance.location in {SkillLocation.POOL, SkillLocation.OFFER, SkillLocation.REWARD}:
                if instance.owner_player_id is not None:
                    raise AssertionError("Unheld skill cannot have an owner")
            if instance.location == SkillLocation.OFFER and instance.offer_player_id is None:
                raise AssertionError("Every OFFER skill needs an offer participant")
            if instance.location != SkillLocation.OFFER and instance.offer_player_id is not None:
                raise AssertionError("Only OFFER skills may have an offer participant")
            if instance.location in {SkillLocation.HELD, SkillLocation.ACTIVE}:
                if instance.owner_player_id is None:
                    raise AssertionError("Held or active skill needs an owner")
            if instance.location != SkillLocation.ACTIVE and instance.active_effect_id is not None:
                raise AssertionError("Only ACTIVE skills may reference an effect")
        if numbers.get(13) != 3 or any(numbers[number] != 1 for number in range(1, 26) if number != 13):
            raise AssertionError("Skill definition counts do not match 27 physical cards")
        return True

    def snapshot(self):
        return {
            instance_id: {
                "location": instance.location.value,
                "owner_player_id": instance.owner_player_id,
                "offer_player_id": instance.offer_player_id,
                "reward_round": instance.reward_round,
                "skill_id": instance.skill_id,
            }
            for instance_id, instance in self.instances.items()
        }

    def _move(
        self,
        instance_id,
        location,
        owner_player_id=None,
        offer_player_id=None,
        reward_round=None,
        active_effect_id=None,
    ):
        instance = self.get(instance_id)
        instance.location = SkillLocation(location)
        instance.owner_player_id = owner_player_id
        instance.offer_player_id = offer_player_id
        instance.reward_round = reward_round
        instance.active_effect_id = active_effect_id
