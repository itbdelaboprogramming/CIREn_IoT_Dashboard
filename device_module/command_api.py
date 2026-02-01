"""
Flask REST API for ESP32 Command Interface

Provides HTTP endpoints for sending commands to ESP32 via serial communication.
Integrates with the main data collector through a shared command queue.
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import logging
from typing import Optional

# Logger for API requests and errors
logger = logging.getLogger(__name__)

# =====================================================
# Flask Application Configuration
# =====================================================

app = Flask(__name__)
CORS(app)  # Enable CORS for cross-origin requests from PHP

# Command whitelist - only these commands are accepted
ALLOWED_COMMANDS = {'on', 'off', 'reset'}

# =====================================================
# API Endpoints
# =====================================================

@app.route('/api/command', methods=['POST'])
def send_command():
    """
    Send command to ESP32 microcontroller(s) via serial port.

    Supports both single-device and multi-device modes:
    - Single device (legacy): Send command to specific device or broadcast
    - Multi-device: Target specific device by device_id

    Request Body:
        {
            "command": "on" | "off" | "reset",
            "device_id": <integer> (optional, broadcasts if omitted)
        }

    Returns:
        JSON response with status and message

    Status Codes:
        200: Command queued successfully
        400: Invalid command or missing parameters
        500: Internal server error
        504: Command queue full (timeout)
    """
    try:
        # Validate request has JSON content type
        if not request.is_json:
            logger.warning("Received non-JSON request")
            return jsonify({
                'status': 'error',
                'message': 'Content-Type must be application/json'
            }), 400

        # Extract parameters from request body
        data = request.get_json()
        command = data.get('command', '').strip().lower()
        device_id = data.get('device_id', None)

        # Validate command is not empty
        if not command:
            logger.warning("Empty command received")
            return jsonify({
                'status': 'error',
                'message': 'Command parameter is required'
            }), 400

        # Validate command against whitelist
        if command not in ALLOWED_COMMANDS:
            logger.warning(f"Invalid command attempted: {command}")
            return jsonify({
                'status': 'error',
                'message': f'Invalid command. Allowed commands: {", ".join(ALLOWED_COMMANDS)}'
            }), 400

        # Validate device_id if provided
        if device_id is not None:
            try:
                device_id = int(device_id)
                if device_id <= 0:
                    raise ValueError("Device ID must be positive")
            except (ValueError, TypeError):
                logger.warning(f"Invalid device_id: {device_id}")
                return jsonify({
                    'status': 'error',
                    'message': 'device_id must be a positive integer'
                }), 400

        # Get command queue from app context
        command_queue = app.config.get('COMMAND_QUEUE')

        if command_queue is None:
            logger.error("Command queue not initialized")
            return jsonify({
                'status': 'error',
                'message': 'Command queue not available'
            }), 500

        # Prepare command data
        # For multi-device support, queue (command, device_id) tuple
        # For backward compatibility, queue just command if device_id is None
        if device_id is not None:
            command_data = (command, device_id)
            target = f"device {device_id}"
        else:
            command_data = (command, None)  # Broadcast
            target = "all devices (broadcast)"

        # Add command to queue with timeout
        try:
            command_queue.put(command_data, timeout=2)
            logger.info(f"Command queued: {command} -> {target}")

            return jsonify({
                'status': 'success',
                'message': f'Command "{command}" queued for {target}',
                'command': command,
                'device_id': device_id,
                'target': target
            }), 200

        except Exception as queue_error:
            logger.error(f"Failed to queue command: {queue_error}")
            return jsonify({
                'status': 'error',
                'message': 'Command queue is full or unavailable'
            }), 504

    except Exception as e:
        logger.error(f"Unexpected error in send_command endpoint: {e}", exc_info=True)
        return jsonify({
            'status': 'error',
            'message': 'Internal server error'
        }), 500


@app.route('/api/status', methods=['GET'])
def get_status():
    """
    Get API status and configuration information.

    Returns system status, allowed commands, and queue information.

    Returns:
        JSON response with status information
    """
    try:
        command_queue = app.config.get('COMMAND_QUEUE')
        queue_size = command_queue.qsize() if command_queue else None

        return jsonify({
            'status': 'online',
            'allowed_commands': list(ALLOWED_COMMANDS),
            'queue_size': queue_size,
            'max_queue_size': app.config.get('MAX_QUEUE_SIZE', 'unknown')
        }), 200

    except Exception as e:
        logger.error(f"Error in get_status endpoint: {e}")
        return jsonify({
            'status': 'error',
            'message': 'Unable to retrieve status'
        }), 500


@app.route('/api/health', methods=['GET'])
def health_check():
    """
    Simple health check endpoint for monitoring.

    Returns:
        JSON response indicating API is running
    """
    return jsonify({
        'status': 'healthy',
        'service': 'ESP32 Command API'
    }), 200


# =====================================================
# Error Handlers
# =====================================================

@app.errorhandler(404)
def not_found(error):
    """Handle 404 errors with JSON response"""
    return jsonify({
        'status': 'error',
        'message': 'Endpoint not found'
    }), 404


@app.errorhandler(405)
def method_not_allowed(error):
    """Handle 405 errors with JSON response"""
    return jsonify({
        'status': 'error',
        'message': 'Method not allowed'
    }), 405


@app.errorhandler(500)
def internal_error(error):
    """Handle 500 errors with JSON response"""
    logger.error(f"Internal server error: {error}")
    return jsonify({
        'status': 'error',
        'message': 'Internal server error'
    }), 500


# =====================================================
# Application Initialization
# =====================================================

def initialize_api(command_queue, host: str = '127.0.0.1', port: int = 5000,
                   max_queue_size: int = 100):
    """
    Initialize Flask API with command queue reference.

    This function is called from main.py to configure the API before starting.

    Args:
        command_queue: Thread-safe queue.Queue for command processing
        host: Host address to bind (default: 127.0.0.1 for localhost only)
        port: Port number to listen on (default: 5000)
        max_queue_size: Maximum command queue size
    """
    app.config['COMMAND_QUEUE'] = command_queue
    app.config['MAX_QUEUE_SIZE'] = max_queue_size
    app.config['HOST'] = host
    app.config['PORT'] = port

    logger.info(f"Flask API initialized on {host}:{port}")
    logger.info(f"Allowed commands: {', '.join(ALLOWED_COMMANDS)}")


def run_api():
    """
    Start Flask development server.

    This should be called from a separate thread to avoid blocking the main data collector.
    """
    host = app.config.get('HOST', '127.0.0.1')
    port = app.config.get('PORT', 5000)

    logger.info(f"Starting Flask API server on http://{host}:{port}")

    # Run Flask with minimal logging to avoid cluttering console
    app.run(
        host=host,
        port=port,
        debug=False,  # Disable debug mode in production
        use_reloader=False,  # Disable reloader (conflicts with threading)
        threaded=True  # Enable threaded mode for concurrent requests
    )
