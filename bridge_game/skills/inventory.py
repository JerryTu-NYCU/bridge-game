"""Read-only per-player access to the central skill ownership ledger."""


class SkillInventory:
    """A view, not a second owner of skill-card state."""

    def __init__(self, pool, player_id):
        self.pool = pool
        self.player_id = player_id

    @property
    def instance_ids(self):
        return self.pool.held_ids(self.player_id)

    def instances(self):
        return tuple(self.pool.get(instance_id) for instance_id in self.instance_ids)

    def to_view(self):
        return [instance.private_dict() for instance in self.instances()]
