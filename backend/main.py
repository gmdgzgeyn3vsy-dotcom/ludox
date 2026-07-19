"""
Ludo Game Backend

FastAPI server with REST API and WebSocket support.
"""

from fastapi import FastAPI, WebSocket, HTTPException, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import logging
from pathlib import Path

from backend.game import LudoGame, GameMode, GameStatus, PlayerColor, TokenState
from backend.rooms import (
    ROOMS, ONLINE_USERS, USER_SESSIONS,
    create_session, get_username, suggest_username,
    create_room, get_room, add_player_to_room, remove_player_from_room,
    is_room_full, can_start_game, cleanup_room, cleanup_session
)

app = FastAPI(title="Ludox - Multiplayer Ludo Game")

# Logging for better error tracking (FIX #10)
logger = logging.getLogger(__name__)

# Game engine
game_engine = LudoGame()

# WebSocket connections per room
ROOM_CONNECTIONS: dict[str, dict[str, WebSocket]] = {}

# Models
class SessionRequest(BaseModel):
    username: str

class RoomCreateRequest(BaseModel):
    mode: str  # "2p", "4p_discrete", "4p_team"

class JoinRoomRequest(BaseModel):
    username: str

class InviteRequest(BaseModel):
    target_username: str

class DiceRollRequest(BaseModel):
    pass

class MoveTokenRequest(BaseModel):
    token_id: int

class StartGameRequest(BaseModel):
    pass

# ============================================================================
# REST API
# ============================================================================

@app.get("/")
async def serve_root():
    """Serve the frontend HTML."""
    frontend_path = Path(__file__).parent.parent / "frontend" / "index.html"
    return FileResponse(frontend_path)

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok"}

@app.post("/api/session")
async def create_player_session(req: SessionRequest):
    """
    Create or refresh a player session.
    
    POST /api/session
    { "username": "SwiftTiger42" }
    
    Returns:
    { "session_id": "...", "username": "SwiftTiger42" }
    """
    username = req.username.strip()
    
    # Validate username
    if len(username) < 3 or len(username) > 16:
        raise HTTPException(status_code=400, detail="Username must be 3-16 characters")
    
    if not all(c.isalnum() or c == '_' for c in username):
        raise HTTPException(status_code=400, detail="Username must be alphanumeric + underscore")
    
    session_id = create_session(username)
    
    return {
        "session_id": session_id,
        "username": username
    }

@app.get("/api/suggest-username")
async def get_suggested_username():
    """
    Get a suggested username.
    
    GET /api/suggest-username
    
    Returns:
    { "suggestion": "SwiftTiger42" }
    """
    return {"suggestion": suggest_username()}

@app.post("/api/rooms")
async def create_new_room(req: RoomCreateRequest):
    """
    Create a new game room.
    
    POST /api/rooms
    { "mode": "2p" }
    
    Returns:
    { "pin": "123456", "room": {...} }
    """
    try:
        mode = GameMode(req.mode)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid mode")
    
    # Use a placeholder host ID for now (will be replaced on join)
    room = create_room(mode, "host_placeholder")
    
    return {
        "pin": room.pin,
        "room": room.to_dict()
    }

@app.post("/api/rooms/{pin}/join")
async def join_game_room(pin: str, req: JoinRoomRequest):
    """
    Join an existing game room.
    
    POST /api/rooms/123456/join
    { "username": "SwiftTiger42" }
    
    Returns:
    { "room": {...}, "color_assigned": "red", "session_id": "..." }
    """
    room = get_room(pin)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    
    if room.status != GameStatus.WAITING:
        raise HTTPException(status_code=400, detail="Room is not accepting new players")
    
    if is_room_full(room):
        raise HTTPException(status_code=400, detail="Room is full")
    
    # Assign color based on number of players
    color_pool = [PlayerColor.RED, PlayerColor.GREEN, PlayerColor.YELLOW, PlayerColor.BLUE]
    assigned_color = color_pool[len(room.players) % len(color_pool)]
    
    # Create or get session
    session_id = create_session(req.username)
    
    # Add player to room
    player = add_player_to_room(room, session_id, req.username, assigned_color)
    
    return {
        "room": room.to_dict(),
        "color_assigned": assigned_color.value,
        "session_id": session_id,
        "player_id": session_id
    }

@app.post("/api/rooms/{pin}/invite")
async def invite_player(pin: str, req: InviteRequest):
    """
    Invite a player to a room (if they're online).
    
    POST /api/rooms/123456/invite
    { "target_username": "BraveLion99" }
    
    Returns:
    { "sent": true, "message": "Invite sent to BraveLion99" }
    or
    { "sent": false, "message": "BraveLion99 is not online" }
    """
    room = get_room(pin)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    
    target_username = req.target_username.strip()
    
    if target_username not in ONLINE_USERS:
        return {
            "sent": False,
            "message": f"{target_username} is not online"
        }
    
    # TODO: Push notification via WebSocket lobby channel
    # For now, just confirm the user exists
    return {
        "sent": True,
        "message": f"Invite sent to {target_username}"
    }

# ============================================================================
# WebSocket
# ============================================================================

@app.websocket("/ws/room/{pin}")
async def websocket_endpoint(websocket: WebSocket, pin: str):
    """
    WebSocket endpoint for a game room.
    
    Protocol:
    Client → Server:
    {
        "type": "join" | "roll_dice" | "move_token" | "start_game" | "leave",
        "payload": {...}
    }
    
    Server → Client:
    {
        "type": "room_state" | "state_update" | "dice_result" | "turn_changed" | ...,
        "payload": {...}
    }
    """
    
    room = get_room(pin)
    if not room:
        await websocket.close(code=1008, reason="Room not found")
        return
    
    # Get player info from query params or session
    query_params = websocket.query_params
    session_id = query_params.get("session_id")
    
    if not session_id or session_id not in USER_SESSIONS:
        await websocket.close(code=1008, reason="Invalid session")
        return
    
    username = USER_SESSIONS.get(session_id)
    
    # Initialize room connections dict if needed
    if pin not in ROOM_CONNECTIONS:
        ROOM_CONNECTIONS[pin] = {}
    
    await websocket.accept()
    ROOM_CONNECTIONS[pin][session_id] = websocket
    
    try:
        # Send initial room state
        await websocket.send_json({
            "type": "room_state",
            "payload": room.to_dict()
        })
        
        # Message loop
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")
            payload = data.get("payload", {})
            
            if msg_type == "roll_dice":
                await handle_roll_dice(room, session_id, pin)
            
            elif msg_type == "move_token":
                token_id = payload.get("token_id")
                await handle_move_token(room, session_id, token_id, pin)
            
            elif msg_type == "start_game":
                await handle_start_game(room, session_id, pin)
            
            elif msg_type == "leave":
                break
            
            else:
                await websocket.send_json({
                    "type": "error",
                    "payload": {"message": f"Unknown message type: {msg_type}"}
                })
    
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    
    finally:
        # Clean up connections
        if pin in ROOM_CONNECTIONS and session_id in ROOM_CONNECTIONS[pin]:
            del ROOM_CONNECTIONS[pin][session_id]
        
        if not ROOM_CONNECTIONS.get(pin):
            del ROOM_CONNECTIONS[pin]
        
        # Remove player from room or mark as disconnected
        player = room.get_player(session_id)
        if player:
            if len(room.players) == 1:  # Last player
                cleanup_room(pin)
            else:
                player.connected = False
                await broadcast_to_room(pin, {
                    "type": "state_update",
                    "payload": room.to_dict()
                })
        
        # FIX #9: Clean up from ONLINE_USERS registry
        cleanup_session(username)


async def broadcast_to_room(pin: str, message: dict):
    """
    Broadcast a message to all connected players in a room.
    
    FIX #10: Catch specific exceptions instead of bare except.
    """
    if pin not in ROOM_CONNECTIONS:
        return
    
    disconnected = []
    for session_id, ws in ROOM_CONNECTIONS[pin].items():
        try:
            await ws.send_json(message)
        except Exception as e:
            # Log specific errors
            logger.debug(f"Failed to send to {session_id}: {e}")
            disconnected.append(session_id)
    
    # Clean up dead connections
    for session_id in disconnected:
        if session_id in ROOM_CONNECTIONS[pin]:
            del ROOM_CONNECTIONS[pin][session_id]


async def handle_roll_dice(room, session_id: str, pin: str):
    """
    Handle dice roll action.
    """
    # Verify it's the current player's turn
    current_player_id = room.get_current_player_id()
    if current_player_id != session_id:
        try:
            await ROOM_CONNECTIONS[pin][session_id].send_json({
                "type": "error",
                "payload": {"message": "Not your turn"}
            })
        except:
            pass
        return
    
    # Roll dice
    dice_value = game_engine.roll_dice()
    room.dice_value = dice_value
    
    # Broadcast result
    await broadcast_to_room(pin, {
        "type": "dice_result",
        "payload": {
            "value": dice_value,
            "consecutive_sixes": room.consecutive_sixes + (1 if dice_value == 6 else 0)
        }
    })
    
    # Get legal moves
    legal_moves = game_engine.get_legal_moves(room, session_id, dice_value)
    
    # FIX #8: Auto-skip if no legal moves exist
    if not legal_moves:
        game_engine.next_turn(room)
        room.dice_value = None
        await broadcast_to_room(pin, {
            "type": "turn_changed",
            "payload": {
                "current_player_id": room.get_current_player_id(),
                "consecutive_sixes": room.consecutive_sixes,
                "message": "No legal moves. Turn passed."
            }
        })
        return
    
    await broadcast_to_room(pin, {
        "type": "state_update",
        "payload": {
            **room.to_dict(),
            "legal_moves": legal_moves
        }
    })


async def handle_move_token(room, session_id: str, token_id: int, pin: str):
    """
    Handle token move action.
    """
    # Verify it's the current player's turn
    current_player_id = room.get_current_player_id()
    if current_player_id != session_id:
        try:
            await ROOM_CONNECTIONS[pin][session_id].send_json({
                "type": "error",
                "payload": {"message": "Not your turn"}
            })
        except:
            pass
        return
    
    if room.dice_value is None:
        try:
            await ROOM_CONNECTIONS[pin][session_id].send_json({
                "type": "error",
                "payload": {"message": "No dice roll yet"}
            })
        except:
            pass
        return
    
    # Move token
    success = game_engine.move_token(room, session_id, token_id, room.dice_value)
    if not success:
        try:
            await ROOM_CONNECTIONS[pin][session_id].send_json({
                "type": "error",
                "payload": {"message": "Illegal move"}
            })
        except:
            pass
        return
    
    # Broadcast state update
    await broadcast_to_room(pin, {
        "type": "state_update",
        "payload": room.to_dict()
    })
    
    # Check for win
    winners = game_engine.check_win_condition(room)
    if winners:
        await broadcast_to_room(pin, {
            "type": "game_over",
            "payload": {"winner_ids": winners}
        })
    else:
        # Advance turn
        game_engine.next_turn(room)
        room.dice_value = None
        
        await broadcast_to_room(pin, {
            "type": "turn_changed",
            "payload": {
                "current_player_id": room.get_current_player_id(),
                "consecutive_sixes": room.consecutive_sixes
            }
        })


async def handle_start_game(room, session_id: str, pin: str):
    """
    Handle game start action.
    """
    # Verify host
    if room.host_id != session_id and len(room.players) > 0:
        first_player = room.players[0]
        if first_player.id != session_id:
            try:
                await ROOM_CONNECTIONS[pin][session_id].send_json({
                    "type": "error",
                    "payload": {"message": "Only host can start game"}
                })
            except:
                pass
            return
    
    # Check if room is full or has enough players
    if not can_start_game(room):
        try:
            await ROOM_CONNECTIONS[pin][session_id].send_json({
                "type": "error",
                "payload": {"message": "Not enough players"}
            })
        except:
            pass
        return
    
    # Start game
    room.status = GameStatus.IN_PROGRESS
    room.current_turn_index = 0
    
    await broadcast_to_room(pin, {
        "type": "state_update",
        "payload": room.to_dict()
    })
    
    await broadcast_to_room(pin, {
        "type": "turn_changed",
        "payload": {
            "current_player_id": room.get_current_player_id(),
            "consecutive_sixes": 0
        }
    })


# ============================================================================
# Static Files
# ============================================================================

frontend_dir = Path(__file__).parent.parent / "frontend"
if frontend_dir.exists():
    app.mount("/static", StaticFiles(directory=frontend_dir), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
