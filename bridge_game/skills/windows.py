"""Reusable single-player and multi-player skill action windows."""

from dataclasses import dataclass, field


class SkillWindowError(ValueError):
    pass


@dataclass
class SecretChoiceWindow:
    window_id: str
    participant_ids: tuple
    allowed_choices: dict
    phase: str = "SKILL_SELECTION"
    submissions: dict = field(default_factory=dict)
    closed: bool = False

    def submit(self, player_id, choice):
        if self.closed:
            raise SkillWindowError("Secret choice window is closed")
        if player_id not in self.participant_ids:
            raise SkillWindowError("Player is not a participant in this window")
        if player_id in self.submissions:
            raise SkillWindowError("Player has already submitted a choice")
        allowed = tuple(self.allowed_choices.get(player_id, ()))
        if choice not in allowed:
            raise SkillWindowError("Choice is not one of this player's candidates")
        self.submissions[player_id] = choice

    def submit_many(self, player_id, choices):
        if self.closed:
            raise SkillWindowError("Secret choice window is closed")
        if player_id not in self.participant_ids:
            raise SkillWindowError("Player is not a participant in this window")
        if player_id in self.submissions:
            raise SkillWindowError("Player has already submitted a choice")
        selected = tuple(choices)
        allowed = tuple(self.allowed_choices.get(player_id, ()))
        if len(set(selected)) != len(selected):
            raise SkillWindowError("Secret choices must be unique")
        if not all(choice in allowed for choice in selected):
            raise SkillWindowError("One or more choices are not allowed")
        self.submissions[player_id] = selected

    @property
    def complete(self):
        return set(self.submissions) == set(self.participant_ids)

    def close(self):
        if not self.complete:
            raise SkillWindowError("Cannot close an incomplete secret choice window")
        self.closed = True

    def to_view(self, player_id):
        if player_id not in self.participant_ids:
            return None
        return {
            "window_id": self.window_id,
            "phase": self.phase,
            "participant_count": len(self.participant_ids),
            "submitted_count": len(self.submissions),
            "submitted_by_me": player_id in self.submissions,
            "complete": self.complete,
            "closed": self.closed,
            # Never expose another participant's choice.
            "my_choice": self.submissions.get(player_id),
        }


@dataclass
class ActivationWindow:
    window_id: str
    player_id: object
    phase: str
    allowed_skill_ids: tuple
    submissions: dict = field(default_factory=dict)
    closed: bool = False

    def submit(self, action, instance_id=None, parameters=None):
        if self.closed:
            raise SkillWindowError("Skill activation window is closed")
        if self.submissions:
            raise SkillWindowError("Only one skill action is allowed in a window")
        if action not in {"USE_SKILL", "SKIP_SKILL"}:
            raise SkillWindowError("Unknown skill window action")
        if action == "USE_SKILL" and instance_id not in self.allowed_skill_ids:
            raise SkillWindowError("Skill instance is not allowed in this window")
        self.submissions[self.player_id] = {
            "action": action,
            "instance_id": instance_id,
            "parameters": dict(parameters or {}),
        }
        self.closed = True
        return self.submissions[self.player_id]

    def to_view(self):
        submission = self.submissions.get(self.player_id)
        return {
            "window_id": self.window_id,
            "phase": self.phase,
            "player_id": self.player_id,
            "allowed_skill_ids": list(self.allowed_skill_ids),
            "submitted": submission is not None,
            "closed": self.closed,
        }


class SkillWindowManager:
    """Owns window state while leaving game state ownership to SkillEngine."""

    def __init__(self):
        self._counter = 0
        self._secret_windows = {}
        self._activation_windows = {}

    def open_secret_choice(
        self,
        round_number,
        participant_ids,
        allowed_choices,
        phase="SKILL_SELECTION",
        window_prefix="skill-selection",
    ):
        if self.active_secret_window is not None:
            raise SkillWindowError("A secret choice window is already active")
        self._counter += 1
        window = SecretChoiceWindow(
            window_id=f"{window_prefix}:r{round_number}:w{self._counter}",
            participant_ids=tuple(participant_ids),
            allowed_choices={key: tuple(value) for key, value in allowed_choices.items()},
            phase=phase,
        )
        self._secret_windows[window.window_id] = window
        return window

    @property
    def active_secret_window(self):
        for window in reversed(tuple(self._secret_windows.values())):
            if not window.closed:
                return window
        return None

    def secret_window(self, window_id):
        try:
            return self._secret_windows[window_id]
        except KeyError as error:
            raise SkillWindowError("Unknown secret choice window") from error

    def submit_secret_choice(self, window_id, player_id, choice):
        window = self.secret_window(window_id)
        window.submit(player_id, choice)
        return window.complete

    def close_secret_choice(self, window_id):
        window = self.secret_window(window_id)
        window.close()
        return dict(window.submissions)

    def open_activation(self, round_number, phase, player_id, allowed_skill_ids):
        self._counter += 1
        window = ActivationWindow(
            window_id=f"skill-use:r{round_number}:{phase}:w{self._counter}",
            player_id=player_id,
            phase=phase,
            allowed_skill_ids=tuple(allowed_skill_ids),
        )
        self._activation_windows[window.window_id] = window
        return window

    def activation_window(self, window_id):
        try:
            return self._activation_windows[window_id]
        except KeyError as error:
            raise SkillWindowError("Unknown skill activation window") from error

    def submit_activation(self, window_id, action, instance_id=None, parameters=None):
        return self.activation_window(window_id).submit(
            action,
            instance_id=instance_id,
            parameters=parameters,
        )
