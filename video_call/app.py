from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit, join_room, leave_room
import os
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-change-in-production')
# Allow Netlify domain and any other origins
socketio = SocketIO(app, cors_allowed_origins="*", logger=True, engineio_logger=True)

# Store connected peers
connected_peers = {}
rooms = {}

@app.route('/')
def index():
    return render_template('index.html')

@socketio.on('connect')
def handle_connect():
    """Handle new client connection"""
    peer_id = request.sid
    connected_peers[peer_id] = {
        'id': peer_id,
        'room': None
    }
    logger.info(f"Client connected: {peer_id}")
    logger.info(f"Total connected peers: {len(connected_peers)}")
    
    # Notify client of their ID
    emit('connected', {'peer_id': peer_id})

@socketio.on('disconnect')
def handle_disconnect():
    """Handle client disconnection"""
    peer_id = request.sid
    
    if peer_id in connected_peers:
        room = connected_peers[peer_id].get('room')
        
        # Notify others in the room
        if room and room in rooms:
            rooms[room].discard(peer_id)
            emit('peer_disconnected', {'peer_id': peer_id}, room=room)
            
            # Clean up empty rooms
            if len(rooms[room]) == 0:
                del rooms[room]
                logger.info(f"Room {room} deleted (empty)")
        
        del connected_peers[peer_id]
        logger.info(f"Client disconnected: {peer_id}")
        logger.info(f"Total connected peers: {len(connected_peers)}")

@socketio.on('join_room')
def handle_join_room(data):
    """Handle client joining a room"""
    peer_id = request.sid
    room = data.get('room', 'default')
    
    join_room(room)
    
    if peer_id in connected_peers:
        connected_peers[peer_id]['room'] = room
    
    if room not in rooms:
        rooms[room] = set()
    
    # Notify existing peers in the room
    existing_peers = list(rooms[room])
    rooms[room].add(peer_id)
    
    logger.info(f"Peer {peer_id} joined room {room}")
    logger.info(f"Room {room} now has {len(rooms[room])} peers")
    
    # Send list of existing peers to the new joiner
    emit('room_joined', {
        'room': room,
        'peer_id': peer_id,
        'existing_peers': existing_peers
    })
    
    # Notify others that a new peer joined
    emit('peer_joined', {'peer_id': peer_id}, room=room, include_self=False)

@socketio.on('offer')
def handle_offer(data):
    """Handle WebRTC offer"""
    sender_id = request.sid
    target_id = data.get('target_id')
    offer = data.get('offer')
    
    if not target_id:
        logger.warning(f"Offer from {sender_id} has no target_id, broadcasting")
        # Fallback to broadcast for backward compatibility
        emit('offer', {
            'offer': offer,
            'sender_id': sender_id
        }, broadcast=True, include_self=False)
    else:
        logger.info(f"Sending offer from {sender_id} to {target_id}")
        emit('offer', {
            'offer': offer,
            'sender_id': sender_id
        }, room=target_id)

@socketio.on('answer')
def handle_answer(data):
    """Handle WebRTC answer"""
    sender_id = request.sid
    target_id = data.get('target_id')
    answer = data.get('answer')
    
    if not target_id:
        logger.warning(f"Answer from {sender_id} has no target_id, broadcasting")
        # Fallback to broadcast for backward compatibility
        emit('answer', {
            'answer': answer,
            'sender_id': sender_id
        }, broadcast=True, include_self=False)
    else:
        logger.info(f"Sending answer from {sender_id} to {target_id}")
        emit('answer', {
            'answer': answer,
            'sender_id': sender_id
        }, room=target_id)

@socketio.on('ice-candidate')
def handle_candidate(data):
    """Handle ICE candidate"""
    sender_id = request.sid
    target_id = data.get('target_id')
    candidate = data.get('candidate')
    
    if not target_id:
        # Fallback to broadcast for backward compatibility
        emit('ice-candidate', {
            'candidate': candidate,
            'sender_id': sender_id
        }, broadcast=True, include_self=False)
    else:
        emit('ice-candidate', {
            'candidate': candidate,
            'sender_id': sender_id
        }, room=target_id)

@socketio.on('get_peers')
def handle_get_peers():
    """Return list of connected peers"""
    peer_id = request.sid
    room = connected_peers.get(peer_id, {}).get('room')
    
    if room and room in rooms:
        peers_in_room = [p for p in rooms[room] if p != peer_id]
        emit('peers_list', {'peers': peers_in_room})
    else:
        emit('peers_list', {'peers': []})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('DEBUG', 'False').lower() == 'true'
    
    logger.info(f"Starting Flask-SocketIO server on port {port}")
    socketio.run(app, host='0.0.0.0', port=port, debug=debug)