"""
Room and session management for Ludo game.

Handles:
- Room creation and PIN generation
- Player session tracking
- Online user registry
"""

import secrets
from typing import Optional, Dict
from backend.game import Room, GameMode, Player, PlayerColor, GameStatus


# Global state
ROOMS: Dict[str, Room] = {}
ONLINE_USERS: Dict[str, str] = {}  # username -> session_id
USER_SESSIONS: Dict[str, str] = {}  # session_id -> username


def generate_pin() -> str:
    """
    Generate a unique 4-6 digit numeric PIN using cryptographically secure random.
    """
    rng = secrets.SystemRandom()
    while True:
        pin = str(rng.randint(100000, 999999))  # 6-digit PIN
        if pin not in ROOMS:
            return pin


def create_session(username: str) -> str:
    """
    Create or refresh a user session.
    
    Args:
        username: Player's username
    
    Returns:
        session_id (string)
    """
    rng = secrets.SystemRandom()
    session_id = secrets.token_hex(16)  # 32-char hex token
    
    # Clean up old session if exists
    for old_session, old_user in list(USER_SESSIONS.items()):
        if old_user == username:
            if username in ONLINE_USERS:
                del ONLINE_USERS[username]
            del USER_SESSIONS[old_session]
    
    # Create new session
    USER_SESSIONS[session_id] = username
    ONLINE_USERS[username] = session_id
    
    return session_id


def get_username(session_id: str) -> Optional[str]:
    """
    Get username from session ID.
    """
    return USER_SESSIONS.get(session_id)


def suggest_username() -> str:
    """
    Suggest a random friendly username.
    
    Returns:
        Suggested username string
    """
    adjectives = [
        "Swift", "Bold", "Clever", "Speedy", "Mighty", "Noble",
        "Bright", "Quick", "Brave", "Keen", "Vivid", "Agile"
    ]
    animals = [
        "Tiger", "Eagle", "Hawk", "Fox", "Wolf", "Lion",
        "Puma", "Raven", "Cobra", "Shark", "Dragon", "Phoenix"
    ]
    
    rng = secrets.SystemRandom()
    adj = rng.choice(adjectives)
    animal = rng.choice(animals)
    num = rng.randint(1, 999)
    
    return f"{adj}{animal}{num}"


def create_room(mode: GameMode, host_id: str) -> Room:
    """
    Create a new game room.
    
    Args:
        mode: Game mode (2p, 4p_discrete, 4p_team)
        host_id: Player ID of the host
    
    Returns:
        New Room object
    """
    pin = generate_pin()
    room = Room(
        pin=pin,
        mode=mode,
        host_id=host_id,
        players=[],
        turn_order=[],
        status=GameStatus.WAITING  # FIX #5: Use enum instead of string
    )
    ROOMS[pin] = room
    return room


def get_room(pin: str) -> Optional[Room]:
    """
    Get a room by PIN.
    """
    return ROOMS.get(pin)


def add_player_to_room(room: Room, player_id: str, username: str, color: PlayerColor) -> Player:
    """
    Add a player to a room.
    
    Args:
        room: Target room
        player_id: Unique player session ID
        username: Player's username
        color: Player's color (red/green/yellow/blue)
    
    Returns:
        Player object
    """
    # FIX #11: Check if player is already in room
    for existing_player in room.players:
        if existing_player.id == player_id:
            return existing_player
    
    player = Player(
        id=player_id,
        username=username,
        color=color,
        connected=True
    )
    room.players.append(player)
    room.turn_order.append(player_id)
    return player


def remove_player_from_room(room: Room, player_id: str) -> bool:
    """
    Remove a player from a room.
    
    Returns:
        True if removed, False if not found
    """
    room.players = [p for p in room.players if p.id != player_id]
    room.turn_order = [pid for pid in room.turn_order if pid != player_id]
    return True


def get_max_players(mode: GameMode) -> int:
    """
    Get the maximum number of players for a mode.
    """
    # FIX #6: Compare with enum instead of string
    if mode == GameMode.TWO_PLAYER:
        return 2
    return 4


def is_room_full(room: Room) -> bool:
    """
    Check if a room has reached its max player count.
    """
    max_players = get_max_players(room.mode)
    return len(room.players) >= max_players


def can_start_game(room: Room) -> bool:
    """
    Check if a room has enough players to start.
    """
    return len(room.players) >= get_max_players(room.mode)


def cleanup_room(pin: str) -> bool:
    """
    Remove a room (e.g., when all players disconnect).
    """
    if pin in ROOMS:
        del ROOMS[pin]
        return True
    return False


def cleanup_session(username: str) -> None:
    """
    Clean up a user session from ONLINE_USERS registry.
    
    FIX #9: Remove from online registry on disconnect.
    """
    if username in ONLINE_USERS:
        session_id = ONLINE_USERS[username]
        del ONLINE_USERS[username]
        if session_id in USER_SESSIONS:
            del USER_SESSIONS[session_id]
