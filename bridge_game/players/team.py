class Team:
    def __init__(self, name, player1, player2, team_id=None):
        self.name = name
        self.team_id = name if team_id is None else team_id
        self.player1 = player1
        self.player2 = player2

    def __contains__(self, player):
        return player == self.player1 or player == self.player2

    @property
    def members(self):
        return (self.player1, self.player2)

    def with_members(self, player1, player2):
        return Team(self.name, player1, player2, team_id=self.team_id)
