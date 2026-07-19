/**
 * Ludox Game Frontend
 *
 * Vanilla JavaScript game client with WebSocket support.
 * Single-page app with screen state machine.
 */

// ============================================================================
// STATE & CONFIG
// ============================================================================

const STATE = {
    currentScreen: 'username',
    sessionId: null,
    username: null,
    roomPin: null,
    room: null,
    ws: null,
    soundEnabled: true,
    wsReconnectAttempts: 0,
    wsReconnectDelay: 1000,
};

const CONFIG = {
    API_BASE: window.location.origin,
    WS_BASE: window.location.protocol === 'https:' ? 'wss:' : 'ws:' + '//' + window.location.host,
    WS_RECONNECT_MAX_ATTEMPTS: 5,
    WS_RECONNECT_DELAY_MS: 2000,
};

// ============================================================================
// SCREEN MANAGEMENT
// ============================================================================

function showScreen(screenName) {
    // Hide all screens
    document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
    
    // Show target screen
    const screen = document.getElementById(`screen-${screenName}`);
    if (screen) {
        screen.classList.add('active');
        STATE.currentScreen = screenName;
    }
}

// ============================================================================
// API CALLS
// ============================================================================

async function apiCall(method, endpoint, body = null) {
    const options = {
        method,
        headers: {
            'Content-Type': 'application/json',
        },
    };
    
    if (body) {
        options.body = JSON.stringify(body);
    }
    
    const response = await fetch(`${CONFIG.API_BASE}${endpoint}`, options);
    if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || 'API Error');
    }
    return response.json();
}

async function createSession(username) {
    const data = await apiCall('POST', '/api/session', { username });
    STATE.sessionId = data.session_id;
    STATE.username = data.username;
    return data;
}

async function suggestUsername() {
    return apiCall('GET', '/api/suggest-username');
}

async function createRoom(mode) {
    return apiCall('POST', '/api/rooms', { mode });
}

async function joinRoom(pin, username) {
    return apiCall('POST', `/api/rooms/${pin}/join`, { username });
}

async function invitePlayer(pin, targetUsername) {
    return apiCall('POST', `/api/rooms/${pin}/invite`, { target_username: targetUsername });
}

// ============================================================================
// WEBSOCKET
// ============================================================================

function connectWebSocket(pin) {
    const wsUrl = `${CONFIG.WS_BASE}/ws/room/${pin}?session_id=${STATE.sessionId}`;
    STATE.ws = new WebSocket(wsUrl);
    
    STATE.ws.onopen = () => {
        console.log('WebSocket connected');
        STATE.wsReconnectAttempts = 0;
        STATE.wsReconnectDelay = CONFIG.WS_RECONNECT_DELAY_MS;
    };
    
    STATE.ws.onmessage = (event) => {
        const message = JSON.parse(event.data);
        handleWebSocketMessage(message);
    };
    
    STATE.ws.onerror = (error) => {
        console.error('WebSocket error:', error);
    };
    
    STATE.ws.onclose = () => {
        console.log('WebSocket disconnected');
        // FIX #12: Attempt to reconnect
        attemptWebSocketReconnect(pin);
    };
}

// FIX #12: WebSocket reconnection with exponential backoff
function attemptWebSocketReconnect(pin) {
    if (STATE.wsReconnectAttempts >= CONFIG.WS_RECONNECT_MAX_ATTEMPTS) {
        console.error('WebSocket reconnection failed after max attempts');
        alert('Lost connection to game. Please refresh the page.');
        return;
    }
    
    STATE.wsReconnectAttempts++;
    console.log(`Attempting WebSocket reconnection (${STATE.wsReconnectAttempts}/${CONFIG.WS_RECONNECT_MAX_ATTEMPTS})...`);
    
    setTimeout(() => {
        if (!STATE.ws || STATE.ws.readyState === WebSocket.CLOSED) {
            connectWebSocket(pin);
        }
    }, STATE.wsReconnectDelay);
    
    // Exponential backoff: double delay for next attempt
    STATE.wsReconnectDelay = Math.min(STATE.wsReconnectDelay * 2, 30000);
}

function handleWebSocketMessage(message) {
    const { type, payload } = message;
    
    switch (type) {
        case 'room_state':
            STATE.room = payload;
            updateLobbyUI();
            break;
        
        case 'state_update':
            STATE.room = payload;
            updateGameUI();
            break;
        
        case 'dice_result':
            handleDiceResult(payload);
            break;
        
        case 'turn_changed':
            handleTurnChanged(payload);
            break;
        
        case 'game_over':
            handleGameOver(payload);
            break;
        
        case 'error':
            alert('Error: ' + payload.message);
            break;
        
        default:
            console.log('Unknown message type:', type);
    }
}

function sendWebSocketMessage(type, payload = {}) {
    if (STATE.ws && STATE.ws.readyState === WebSocket.OPEN) {
        STATE.ws.send(JSON.stringify({ type, payload }));
    } else {
        console.warn('WebSocket not ready');
    }
}

// ============================================================================
// EVENT HANDLERS
// ============================================================================

// Username screen
document.getElementById('suggest-username-btn')?.addEventListener('click', async (e) => {
    e.preventDefault();
    try {
        const data = await suggestUsername();
        document.getElementById('username-input').value = data.suggestion;
    } catch (err) {
        alert('Error: ' + err.message);
    }
});

document.getElementById('username-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const username = document.getElementById('username-input').value.trim();
    
    if (username.length < 3 || username.length > 16) {
        alert('Username must be 3-16 characters');
        return;
    }
    
    try {
        await createSession(username);
        document.getElementById('menu-username').textContent = username;
        showScreen('menu');
    } catch (err) {
        alert('Error: ' + err.message);
    }
});

// Main menu
document.getElementById('btn-create-room')?.addEventListener('click', () => {
    showScreen('create-room');
});

document.getElementById('btn-join-room')?.addEventListener('click', () => {
    showScreen('join-room');
});

// Create room
document.querySelectorAll('.btn-mode').forEach(btn => {
    btn.addEventListener('click', async () => {
        const mode = btn.dataset.mode;
        try {
            const data = await createRoom(mode);
            STATE.roomPin = data.pin;
            STATE.room = data.room;
            connectWebSocket(data.pin);
            showScreen('lobby');
            updateLobbyUI();
        } catch (err) {
            alert('Error: ' + err.message);
        }
    });
});

document.getElementById('btn-create-back')?.addEventListener('click', () => {
    showScreen('menu');
});

// Join room
document.getElementById('join-room-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const pin = document.getElementById('join-pin-input').value.trim();
    
    try {
        const data = await joinRoom(pin, STATE.username);
        STATE.roomPin = pin;
        STATE.room = data.room;
        connectWebSocket(pin);
        showScreen('lobby');
        updateLobbyUI();
    } catch (err) {
        alert('Error: ' + err.message);
    }
});

document.getElementById('btn-join-back')?.addEventListener('click', () => {
    showScreen('menu');
});

// Lobby
document.getElementById('btn-copy-pin')?.addEventListener('click', () => {
    const pin = document.getElementById('lobby-pin').textContent;
    navigator.clipboard.writeText(pin).then(() => {
        alert('PIN copied to clipboard!');
    });
});

document.getElementById('btn-send-invite')?.addEventListener('click', async () => {
    const target = document.getElementById('invite-input').value.trim();
    if (!target) return;
    
    try {
        const result = await invitePlayer(STATE.roomPin, target);
        alert(result.message);
        document.getElementById('invite-input').value = '';
    } catch (err) {
        alert('Error: ' + err.message);
    }
});

document.getElementById('btn-start-game')?.addEventListener('click', () => {
    sendWebSocketMessage('start_game');
});

document.getElementById('btn-leave-room')?.addEventListener('click', () => {
    if (STATE.ws) {
        sendWebSocketMessage('leave');
        STATE.ws.close();
    }
    showScreen('menu');
});

// Game screen
document.getElementById('btn-roll-dice')?.addEventListener('click', () => {
    sendWebSocketMessage('roll_dice');
});

document.getElementById('btn-mute')?.addEventListener('click', (e) => {
    STATE.soundEnabled = !STATE.soundEnabled;
    e.target.textContent = STATE.soundEnabled ? '🔊' : '🔇';
});

document.getElementById('btn-play-again')?.addEventListener('click', () => {
    showScreen('menu');
});

document.getElementById('btn-main-menu')?.addEventListener('click', () => {
    showScreen('menu');
});

// ============================================================================
// UI UPDATES
// ============================================================================

function updateLobbyUI() {
    if (!STATE.room) return;
    
    // Update PIN display
    document.getElementById('lobby-pin').textContent = STATE.room.pin;
    
    // Update players grid
    const playersGrid = document.getElementById('players-grid');
    playersGrid.innerHTML = '';
    
    if (STATE.room.players && STATE.room.players.length > 0) {
        STATE.room.players.forEach(player => {
            const card = document.createElement('div');
            card.className = 'player-card';
            
            const colorClass = {
                'red': '#ef4444',
                'green': '#22c55e',
                'yellow': '#eab308',
                'blue': '#0ea5e9'
            }[player.color] || '#6366f1';
            
            const colorEmoji = {
                'red': '🔴',
                'green': '🟢',
                'yellow': '🟡',
                'blue': '🔵'
            }[player.color] || '⚫';
            
            card.innerHTML = `
                <div class="player-color" style="background-color: ${colorClass};">${colorEmoji}</div>
                <div class="player-name">${player.username}</div>
                <div class="player-status">${player.connected ? 'Connected' : 'Disconnected'}</div>
            `;
            
            playersGrid.appendChild(card);
        });
    }
    
    // Update start button
    const maxPlayers = STATE.room.mode === '2p' ? 2 : 4;
    const startBtn = document.getElementById('btn-start-game');
    if (startBtn) {
        startBtn.disabled = STATE.room.players.length < maxPlayers;
    }
}

function updateGameUI() {
    if (!STATE.room) return;
    
    // Update turn indicator
    const currentPlayerId = STATE.room.current_player_id;
    const currentPlayer = STATE.room.players.find(p => p.id === currentPlayerId);
    if (currentPlayer) {
        document.getElementById('turn-indicator').textContent = `${currentPlayer.username}'s Turn`;
    }
    
    // Update legal moves
    const legalMovesDiv = document.getElementById('legal-moves');
    if (legalMovesDiv) {
        legalMovesDiv.innerHTML = '';
        
        if (STATE.room.legal_moves && STATE.room.legal_moves.length > 0) {
            const title = document.createElement('div');
            title.className = 'legal-moves-title';
            title.textContent = 'Select a token to move:';
            legalMovesDiv.appendChild(title);
            
            const buttonsDiv = document.createElement('div');
            buttonsDiv.className = 'token-buttons';
            
            STATE.room.legal_moves.forEach(tokenId => {
                const btn = document.createElement('button');
                btn.className = 'btn-primary token-btn';
                btn.textContent = `Token ${tokenId + 1}`;
                btn.addEventListener('click', () => {
                    sendWebSocketMessage('move_token', { token_id: tokenId });
                });
                buttonsDiv.appendChild(btn);
            });
            
            legalMovesDiv.appendChild(buttonsDiv);
        }
    }
    
    // Redraw board
    drawBoard();
}

function handleDiceResult(payload) {
    const diceDisplay = document.getElementById('dice-value');
    if (diceDisplay) {
        diceDisplay.textContent = payload.value;
        diceDisplay.classList.add('dice-rolling');
        
        setTimeout(() => {
            diceDisplay.classList.remove('dice-rolling');
        }, 600);
    }
    
    playSound('dice-roll');
}

function handleTurnChanged(payload) {
    const logDiv = document.getElementById('game-log');
    if (logDiv) {
        const entry = document.createElement('div');
        entry.className = 'log-entry';
        const player = STATE.room.players.find(p => p.id === payload.current_player_id);
        entry.textContent = `➜ ${player?.username || 'Unknown'}'s turn`;
        logDiv.insertBefore(entry, logDiv.firstChild);
    }
}

function handleGameOver(payload) {
    const winner = STATE.room.players.find(p => p.id === payload.winner_ids[0]);
    document.getElementById('gameover-title').textContent = `🎉 ${winner?.username || 'Player'} Won!`;
    document.getElementById('gameover-message').textContent = 'Congratulations on the victory!';
    showScreen('gameover');
    
    playSound('win');
}

// ============================================================================
// BOARD RENDERING
// ============================================================================

function drawBoard() {
    const canvas = document.getElementById('board-canvas');
    if (!canvas || !STATE.room) return;
    
    const ctx = canvas.getContext('2d');
    const size = 400;
    canvas.width = size;
    canvas.height = size;
    
    // Clear canvas
    ctx.fillStyle = '#f3f4f6';
    ctx.fillRect(0, 0, size, size);
    
    // Draw board background
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(50, 50, 300, 300);
    ctx.strokeStyle = '#d1d5db';
    ctx.lineWidth = 2;
    ctx.strokeRect(50, 50, 300, 300);
    
    // Draw center
    ctx.fillStyle = '#6366f1';
    ctx.beginPath();
    ctx.arc(200, 200, 30, 0, Math.PI * 2);
    ctx.fill();
    
    // Draw colored quadrants
    const colors = [
        { color: '#ef4444', x: 80, y: 80 },   // Red
        { color: '#22c55e', x: 280, y: 80 },  // Green
        { color: '#eab308', x: 280, y: 280 }, // Yellow
        { color: '#0ea5e9', x: 80, y: 280 }   // Blue
    ];
    
    colors.forEach(c => {
        ctx.fillStyle = c.color;
        ctx.globalAlpha = 0.1;
        ctx.fillRect(c.x - 30, c.y - 30, 60, 60);
        ctx.globalAlpha = 1.0;
    });
    
    // Draw tokens
    if (STATE.room.players) {
        STATE.room.players.forEach((player, index) => {
            player.tokens.forEach((token, tokenIndex) => {
                const x = 80 + (index % 2) * 200 + (tokenIndex % 2) * 30;
                const y = 80 + Math.floor(index / 2) * 200 + Math.floor(tokenIndex / 2) * 30;
                
                const colorMap = {
                    'red': '#ef4444',
                    'green': '#22c55e',
                    'yellow': '#eab308',
                    'blue': '#0ea5e9'
                };
                
                ctx.fillStyle = colorMap[player.color];
                ctx.beginPath();
                ctx.arc(x, y, 8, 0, Math.PI * 2);
                ctx.fill();
                
                ctx.strokeStyle = '#ffffff';
                ctx.lineWidth = 2;
                ctx.stroke();
            });
        });
    }
}

// ============================================================================
// SOUND EFFECTS
// ============================================================================

function playSound(soundName) {
    if (!STATE.soundEnabled) return;
    
    // Use Web Audio API for simple tones
    const audioContext = new (window.AudioContext || window.webkitAudioContext)();
    
    switch (soundName) {
        case 'dice-roll':
            playTone(audioContext, 440, 0.1);
            break;
        case 'win':
            playTone(audioContext, 523, 0.2);
            playTone(audioContext, 659, 0.2);
            break;
        default:
            break;
    }
}

function playTone(audioContext, frequency, duration) {
    const oscillator = audioContext.createOscillator();
    const gainNode = audioContext.createGain();
    
    oscillator.connect(gainNode);
    gainNode.connect(audioContext.destination);
    
    oscillator.frequency.value = frequency;
    gainNode.gain.setValueAtTime(0.3, audioContext.currentTime);
    gainNode.gain.exponentialRampToValueAtTime(0.01, audioContext.currentTime + duration);
    
    oscillator.start(audioContext.currentTime);
    oscillator.stop(audioContext.currentTime + duration);
}

// ============================================================================
// INITIALIZATION
// ============================================================================

function init() {
    console.log('Ludox initialized');
    showScreen('username');
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
} else {
    init();
}
