# Ludox – Multiplayer Ludo Game

A free, ad-free, real-time multiplayer web-based Ludo game inspired by Ludo King. Play with 2 or 4 players in real time using invite-based rooms.

## Features

- 🎮 **Real-time multiplayer** — WebSocket-based synchronization for smooth gameplay
- 📱 **Responsive design** — Works on phone, tablet, and desktop
- 🎲 **True random dice rolls** — Server-side using `secrets.SystemRandom()`
- 🎨 **Smooth animations** — Dice rolling, token movement, captures
- 🔊 **Optional sound effects** — Royalty-free SFX (mutable)
- 🛡️ **Server-authoritative** — All game logic validated server-side
- 🚀 **Simple stack** — HTML/CSS/Vanilla JS frontend, Python FastAPI backend, no build step
- 🐳 **Docker-ready** — Containerized for easy deployment

## Tech Stack

| Layer | Tech |
|-------|------|
| Frontend | HTML5, CSS3, Vanilla JavaScript (ES Modules) |
| Backend | Python 3.11+, FastAPI |
| Realtime | WebSockets (Starlette) |
| State | In-memory (ROOMS, ONLINE_USERS) |
| Server | Uvicorn |
| Randomness | `secrets.SystemRandom()` (cryptographically secure) |

## Project Structure

```
ludox/
├── backend/
│   ├── main.py           # FastAPI app, REST routes, WebSocket endpoint
│   ├── game.py           # Game engine (rules, board, token logic)
│   ├── rooms.py          # Room management, player sessions
│   └── requirements.txt   # Python dependencies
├── frontend/
│   ├── index.html        # UI screens, board layout
│   ├── styles.css        # Responsive design
│   ├── app.js            # Game client, WebSocket handler, animations
│   └── assets/
│       └── sfx/          # Sound effects
├── Dockerfile            # Container definition
├── docker-compose.yml    # Local dev environment
├── .dockerignore         # Build optimization
├── .gitignore            # Git exclusions
└── README.md             # This file
```

## Quick Start

### Local Development

**Prerequisites:** Python 3.11+, pip

1. **Clone and navigate:**
   ```bash
   git clone https://github.com/gmdgzgeyn3vsy-dotcom/ludox.git
   cd ludox
   ```

2. **Install dependencies:**
   ```bash
   pip install -r backend/requirements.txt
   ```

3. **Run the server:**
   ```bash
   uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
   ```

4. **Open in your browser:**
   ```
   http://localhost:8000
   ```

### Docker

1. **Build and run:**
   ```bash
   docker-compose up --build
   ```

2. **Open:**
   ```
   http://localhost:8000
   ```

## Game Rules

### Standard Ludo Rules

- **Board:** 52-square outer track + 4 home stretches (6 squares each) + 4 base yards (4 tokens each)
- **Starting:** Tokens leave the base only on rolling a **6**
- **Extra turns:** Rolling a 6 grants another roll; **three consecutive 6s** forfeits the turn
- **Capturing:** Landing exactly on an opponent's token sends it back to base (except on safe squares)
- **Safe squares:** 8 starred squares (color entry + 4 intersections) — tokens cannot be captured
- **Home stretch:** Must land exactly on the final center home cell
- **Winning:** First player to get all 4 tokens home wins

### Game Modes

- **2-Player:** Head-to-head Ludo
- **4-Player Discrete:** Free-for-all, each player for themselves
- **4-Player Team:** Diagonal pairs (Red+Yellow vs Green+Blue) with shared win condition

## User Flow

1. **Enter username** — Suggested name or custom (3–16 chars, alphanumeric + underscore)
2. **Create or join a room** — Create new (pick mode) or join by PIN / username invite
3. **Lobby** — Wait for players, see room PIN, invite others
4. **Game** — Roll dice, move tokens, capture opponents, reach home
5. **Win screen** — Celebrate or play again

## API & WebSocket Contract

### REST Endpoints

- `POST /api/session` — Create/refresh session
- `GET /api/suggest-username` — Get username suggestion
- `POST /api/rooms` — Create a new room
- `POST /api/rooms/{pin}/join` — Join a room
- `POST /api/rooms/{pin}/invite` — Invite a player by username

### WebSocket (`wss://host/ws/room/{pin}`)

**Client → Server:**
- `{"type": "join", "payload": {...}}`
- `{"type": "roll_dice", "payload": {}}`
- `{"type": "move_token", "payload": {"token_id": 0}}`
- `{"type": "start_game", "payload": {}}`
- `{"type": "leave", "payload": {}}`

**Server → Client:**
- `{"type": "room_state", "payload": {...}}`
- `{"type": "state_update", "payload": {...}}`
- `{"type": "dice_result", "payload": {"value": 6, "consecutive_sixes": 1}}`
- `{"type": "turn_changed", "payload": {"player_id": "..."}}`
- `{"type": "token_captured", "payload": {...}}`
- `{"type": "game_over", "payload": {"winners": [...]}}`
- `{"type": "error", "payload": {"message": "..."}}`

## Development Roadmap

### Phase 1: Core Game (Current)
- ✅ Backend scaffold and game engine
- ✅ 2-player gameplay with correct rules
- ✅ WebSocket synchronization
- ✅ Frontend UI and board rendering
- ✅ Dice animation
- ✅ Token movement animation
- ✅ Basic sound effects

### Phase 2: Full Modes
- ⏳ 4-player discrete mode
- ⏳ 4-player team mode
- ⏳ Team play UI (seat picker, shared win)

### Phase 3: Polish
- ⏳ Turn timer
- ⏳ Reconnection handling
- ⏳ Mobile responsiveness enhancements
- ⏳ Sound mute toggle

### Phase 4: Advanced (Post-v1)
- ⏳ Game history / statistics
- ⏳ Redis persistence (game state on server restart)
- ⏳ CPU player bots
- ⏳ Chat / spectator mode
- ⏳ PWA (installable app)

## Deployment

### Fly.io

```bash
flyctl auth login
flyctl launch
flyctl deploy
```

### Render / Railway

Connect your GitHub repo and deploy from the dashboard.

### Self-hosted VPS

```bash
git clone https://github.com/gmdgzgeyn3vsy-dotcom/ludox.git
cd ludox
docker-compose up -d
```

Then use nginx/Caddy as a reverse proxy.

## Known Limitations (v1)

- Game state is in-memory — lost on server restart (swap for Redis/SQLite later)
- No persistent user accounts — session-based only
- No spectator mode or chat (can be fast-follow)
- Turn timer is optional (not v1 blocker)
- Single-process server (upgrade to multi-process / k8s for scale)

## Contributing

Contributions welcome! Please:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/my-feature`)
3. Commit changes with clear messages
4. Push and open a pull request
5. Ensure tests pass and code is readable

## License

MIT License — see LICENSE file for details.

## Support

For issues, questions, or feature requests, open a GitHub issue or contact the maintainers.

---

**Made with ❤️ for Ludo lovers everywhere.**
