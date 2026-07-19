"""
Ludo Game Engine

Pure game logic, decoupled from FastAPI/WebSocket transport.
All rules are implemented here; frontend/backend only calls these functions.
"""

from dataclasses import dataclass, field
from typing import Optional
from enum import Enum
import secrets


class PlayerColor(str, Enum):
    RED = "red"
    GREEN = "green"
    YELLOW = "yellow"
    BLUE = "blue"


class TokenState(str, Enum):
    BASE = "base"
    ACTIVE = "active"
    HOME = "home"


class GameMode(str, Enum):
    TWO_PLAYER = "2p"
    FOUR_PLAYER_DISCRETE = "4p_discrete"
    FOUR_PLAYER_TEAM = "4p_team"


class GameStatus(str, Enum):
    WAITING = "waiting"
    IN_PROGRESS = "in_progress"
    FINISHED = "finished"


@dataclass
class Token:
    """Represents a single token on the board."""
    id: int  # 0-3
    state: TokenState = TokenState.BASE
    position: int = 0  # 0-51 for outer track, 52-57 for home stretch, 58 for home

    def to_dict(self):
        return {
            "id": self.id,
            "state": self.state.value,
            "position": self.position,
        }


@dataclass
class Player:
    """Represents a player in the game."""
    id: str
    username: str
    color: PlayerColor
    team: Optional[str] = None  # "A" or "B" for team play
    connected: bool = True
    tokens: list = field(default_factory=list)

    def __post_init__(self):
        if not self.tokens:
            self.tokens = [Token(i) for i in range(4)]

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "color": self.color.value,
            "team": self.team,
            "connected": self.connected,
            "tokens": [t.to_dict() for t in self.tokens],
        }


@dataclass
class Room:
    """Represents a game room."""
    pin: str
    mode: GameMode
    host_id: str
    players: list[Player] = field(default_factory=list)
    turn_order: list[str] = field(default_factory=list)  # player IDs
    current_turn_index: int = 0
    dice_value: Optional[int] = None
    consecutive_sixes: int = 0
    status: GameStatus = GameStatus.WAITING
    winner_ids: list[str] = field(default_factory=list)

    def to_dict(self):
        return {
            "pin": self.pin,
            "mode": self.mode.value,
            "host_id": self.host_id,
            "players": [p.to_dict() for p in self.players],
            "turn_order": self.turn_order,
            "current_turn_index": self.current_turn_index,
            "current_player_id": self.get_current_player_id(),
            "dice_value": self.dice_value,
            "consecutive_sixes": self.consecutive_sixes,
            "status": self.status.value,
            "winner_ids": self.winner_ids,
        }

    def get_current_player_id(self) -> Optional[str]:
        """Get the player ID of the current turn."""
        if self.turn_order and self.current_turn_index < len(self.turn_order):
            return self.turn_order[self.current_turn_index]
        return None

    def get_player(self, player_id: str) -> Optional[Player]:
        """Get a player by ID."""
        for p in self.players:
            if p.id == player_id:
                return p
        return None


class LudoGame:
    """Game engine for Ludo."""

    # Board layout
    OUTER_TRACK_LENGTH = 52
    HOME_STRETCH_LENGTH = 6
    HOME_POSITION = 58  # Final home cell
    TOKENS_PER_PLAYER = 4

    # Safe squares (cannot be captured)
    SAFE_SQUARES = {
        0,  # Red entry
        13,  # Green entry
        26,  # Yellow entry
        39,  # Blue entry
        8, 21, 34, 47,  # Center safe squares
    }

    # Color starting positions (entry to outer track)
    COLOR_START_POSITION = {
        PlayerColor.RED: 0,
        PlayerColor.GREEN: 13,
        PlayerColor.YELLOW: 26,
        PlayerColor.BLUE: 39,
    }

    # Home entry positions (when moving to home stretch)
    HOME_ENTRY_POSITION = {
        PlayerColor.RED: 0,
        PlayerColor.GREEN: 13,
        PlayerColor.YELLOW: 26,
        PlayerColor.BLUE: 39,
    }

    def __init__(self):
        self.rng = secrets.SystemRandom()

    def roll_dice(self) -> int:
        """Roll the dice (1-6). Uses cryptographically secure random."""
        return self.rng.randint(1, 6)

    def get_legal_moves(self, room: Room, player_id: str, dice_value: int) -> list[int]:
        """
        Get list of token IDs that can be moved with the given dice value.
        
        Args:
            room: The game room
            player_id: ID of the player
            dice_value: The dice roll value (1-6)
        
        Returns:
            List of token IDs (0-3) that can legally move
        """
        player = room.get_player(player_id)
        if not player:
            return []

        legal_moves = []

        for token in player.tokens:
            if self._can_move_token(room, player, token, dice_value):
                legal_moves.append(token.id)

        return legal_moves

    def _can_move_token(self, room: Room, player: Player, token: Token, dice_value: int) -> bool:
        """
        Check if a specific token can be moved with the given dice value.
        """
        # Token in base — can only move out with a 6
        if token.state == TokenState.BASE:
            return dice_value == 6

        # Token in home — cannot move
        if token.state == TokenState.HOME:
            return False

        # Token is active — check if it can reach home or stay on board
        if token.state == TokenState.ACTIVE:
            new_position = token.position + dice_value
            # Check if move would go beyond home
            if new_position > self.HOME_POSITION:
                return False
            return True

        return False

    def move_token(self, room: Room, player_id: str, token_id: int, dice_value: int) -> bool:
        """
        Move a token by the dice value. Handles all side effects (captures, home, etc.).
        
        Returns:
            True if move was successful, False otherwise
        """
        player = room.get_player(player_id)
        if not player or token_id >= len(player.tokens):
            return False

        token = player.tokens[token_id]

        # Check if move is legal
        if not self._can_move_token(room, player, token, dice_value):
            return False

        # Move token from base to active on roll of 6
        if token.state == TokenState.BASE and dice_value == 6:
            token.state = TokenState.ACTIVE
            token.position = self.COLOR_START_POSITION[player.color]
            # After leaving base, consecutive_sixes will be incremented but NOT reset
            # (This is correct: only 3 consecutive 6s cause forfeit, not leaving base)
            return True

        # Move active token
        if token.state == TokenState.ACTIVE:
            old_position = token.position
            new_position = old_position + dice_value

            # Check if token reaches home
            if new_position > self.HOME_POSITION:
                # Overshoot: cannot move
                return False
            
            if new_position == self.HOME_POSITION:
                # Exact landing on home
                token.state = TokenState.HOME
                token.position = self.HOME_POSITION
                return True

            token.position = new_position

            # Check for captures
            self._handle_captures(room, player, token)
            return True

        return False

    def _handle_captures(self, room: Room, moving_player: Player, moving_token: Token):
        """
        Check if the moving token lands on an opponent's token and capture it.
        Respects block rule: 2+ same-color tokens on same square cannot be captured.
        """
        landing_position = moving_token.position

        # Safe squares cannot be captured
        if landing_position in self.SAFE_SQUARES:
            return

        # Check for opponent tokens at this position
        for opponent in room.players:
            if opponent.id == moving_player.id:
                continue

            # Team play: teammates cannot capture each other
            if room.mode == GameMode.FOUR_PLAYER_TEAM:
                if moving_player.team and opponent.team == moving_player.team:
                    continue

            # Count opponent's active tokens at landing position
            tokens_at_position = [
                t for t in opponent.tokens
                if t.state == TokenState.ACTIVE and t.position == landing_position
            ]

            # Block rule: 2+ tokens cannot be captured
            if len(tokens_at_position) >= 2:
                continue

            # Capture single token
            if len(tokens_at_position) == 1:
                token_to_capture = tokens_at_position[0]
                token_to_capture.state = TokenState.BASE
                token_to_capture.position = 0

    def next_turn(self, room: Room) -> None:
        """
        Advance to the next player's turn. Handle consecutive sixes.
        """
        # Three consecutive sixes: forfeit turn
        if room.consecutive_sixes >= 3:
            room.consecutive_sixes = 0
            self._advance_turn(room)
            return

        # Non-6 roll: advance turn
        if room.dice_value != 6:
            room.consecutive_sixes = 0
            self._advance_turn(room)
            return

        # 6 roll: player gets another turn (don't advance)
        room.consecutive_sixes += 1

    def _advance_turn(self, room: Room) -> None:
        """Move to the next player in turn order."""
        if not room.turn_order:
            return
        room.current_turn_index = (room.current_turn_index + 1) % len(room.turn_order)
        room.consecutive_sixes = 0

    def check_win_condition(self, room: Room) -> list[str]:
        """
        Check if the game is won. Returns list of winner player IDs.
        For discrete modes: list of 1+ players who reached home first.
        For team mode: list of all players on the winning team.
        """
        if room.status == GameStatus.FINISHED:
            return room.winner_ids

        # Check each player's win status
        for player in room.players:
            all_home = all(t.state == TokenState.HOME for t in player.tokens)

            if all_home:
                if room.mode == GameMode.FOUR_PLAYER_TEAM:
                    # Team mode: check if teammate also has all home
                    teammate = None
                    for p in room.players:
                        if p.id != player.id and p.team == player.team:
                            teammate = p
                            break

                    if teammate and all(t.state == TokenState.HOME for t in teammate.tokens):
                        # Both teammates home: team wins
                        room.status = GameStatus.FINISHED
                        team_players = [p.id for p in room.players if p.team == player.team]
                        room.winner_ids = team_players
                        return room.winner_ids
                else:
                    # Discrete mode: first player home wins
                    room.status = GameStatus.FINISHED
                    room.winner_ids = [player.id]
                    return room.winner_ids

        return []
