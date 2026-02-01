"""
Multi-Device ESP-NOW Gateway Data Collector
Binary protocol implementation for ESP32 gateway with multiple peer devices
Supports dynamic device registration and sensor type discovery
"""

import serial
import time
import logging
from datetime import datetime
from threading import Thread, Lock
from queue import Queue
from typing import Optional

# Import new multi-device modules
from binary_protocol import BinaryProtocolParser
from device_registry import DeviceRegistry
from handshake_manager import HandshakeManager
from multi_device_handler import MultiDeviceBufferedHandler

# Import existing modules
from main import DatabaseManager
import command_api

# =====================================================
# Configuration
# =====================================================

DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '',
    'database': 'ciren_dashboard',
    'charset': 'utf8mb4'
}

SERIAL_CONFIG = {
    'port': 'COM5',  # Gateway serial port
    'baudrate': 115200,
    'timeout': 1
}

# Command API Configuration
API_CONFIG = {
    'host': '127.0.0.1',
    'port': 5000,
    'max_queue_size': 100
}

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('multidevice_receiver.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)

# Fix Windows console encoding
import sys
if sys.platform == 'win32':
    import os
    os.system('chcp 65001 > nul')

# =====================================================
# Binary Serial Receiver
# =====================================================

class BinarySerialReceiver:
    """
    Serial receiver for binary protocol communication

    Handles binary frame reading and writing with thread-safe operations.
    """

    def __init__(self, port: str, baudrate: int = 115200):
        """
        Initialize binary serial connection

        Args:
            port: Serial port name (e.g., 'COM5')
            baudrate: Communication speed (default: 115200)
        """
        try:
            self.ser = serial.Serial(port, baudrate, timeout=1)
            self.write_lock = Lock()
            self.frames_received = 0
            self.frames_sent = 0
            logging.info(f"[OK] Serial port {port} opened at {baudrate} baud (Binary Protocol)")
        except Exception as e:
            logging.error(f"[ERROR] Failed to open serial port: {e}")
            raise

    def read_frame(self) -> tuple:
        """
        Read one binary frame from serial port

        Returns:
            (msg_type, payload_dict) or (None, None) if invalid/incomplete
        """
        try:
            msg_type, payload = BinaryProtocolParser.parse_frame(self.ser)

            if msg_type is not None:
                self.frames_received += 1
                logging.debug(f"Frame received: type=0x{msg_type:02X}, payload={payload}")

            return (msg_type, payload)

        except Exception as e:
            logging.error(f"[ERROR] Error reading binary frame: {e}")
            return (None, None)

    def send_frame(self, frame_bytes: bytes) -> bool:
        """
        Send binary frame to serial port (thread-safe)

        Args:
            frame_bytes: Complete frame bytes to send

        Returns:
            True on success, False on failure
        """
        try:
            with self.write_lock:
                self.ser.write(frame_bytes)
                self.ser.flush()
                self.frames_sent += 1
                logging.debug(f"Frame sent: {len(frame_bytes)} bytes")
                return True

        except Exception as e:
            logging.error(f"[ERROR] Failed to send frame: {e}")
            return False

    def close(self):
        """Close serial connection"""
        if self.ser and self.ser.is_open:
            self.ser.close()
            logging.info(f"Serial port closed (RX: {self.frames_received}, TX: {self.frames_sent})")

# =====================================================
# Command Processor for Multi-Device
# =====================================================

class MultiDeviceCommandProcessor:
    """
    Command processor with MAC-addressed command routing

    Processes commands from queue and routes them to specific devices via gateway.
    """

    def __init__(self, serial_receiver, command_queue, device_registry):
        """
        Initialize multi-device command processor

        Args:
            serial_receiver: BinarySerialReceiver instance
            command_queue: Thread-safe Queue with (command, device_id) tuples
            device_registry: DeviceRegistry for MAC lookup
        """
        self.serial_receiver = serial_receiver
        self.command_queue = command_queue
        self.device_registry = device_registry
        self.running = False
        self.worker_thread = None
        self.commands_processed = 0

    def _process_commands(self):
        """Background thread worker that processes commands from queue"""
        logging.info("[OK] Multi-device command processor started")

        while self.running:
            try:
                # Wait for command with timeout
                command_data = self.command_queue.get(timeout=1)

                # Parse command data
                if isinstance(command_data, tuple):
                    command, device_id = command_data
                else:
                    # Backward compatibility: broadcast command
                    command = command_data
                    device_id = None

                # Get MAC address for device
                if device_id:
                    mac = self.device_registry.get_mac_by_id(device_id)
                    if not mac:
                        logging.error(f"Unknown device ID: {device_id}")
                        self.command_queue.task_done()
                        continue
                else:
                    # Broadcast to all devices
                    mac = "BROADCAST"

                # Encode and send command
                frame = BinaryProtocolParser.encode_command(mac, command)

                if not frame:
                    logging.error(f"Failed to encode command '{command}' for {mac}")
                    self.command_queue.task_done()
                    continue

                success = self.serial_receiver.send_frame(frame)

                if success:
                    self.commands_processed += 1
                    logging.info(
                        f"[CMD] Command sent to {mac}: {command} "
                        f"(Total: {self.commands_processed})"
                    )
                else:
                    logging.warning(f"[WARN] Failed to send command to {mac}")

                self.command_queue.task_done()

            except Exception as e:
                if "Empty" not in str(e):
                    logging.error(f"[ERROR] Command processing error: {e}")

        logging.info("Multi-device command processor stopped")

    def start(self):
        """Start command processing thread"""
        self.running = True
        self.worker_thread = Thread(target=self._process_commands, daemon=True)
        self.worker_thread.start()
        logging.info("[OK] Multi-device command processor ready")

    def stop(self):
        """Stop command processing thread"""
        self.running = False
        if self.worker_thread:
            self.worker_thread.join(timeout=2)
        logging.info(
            f"Multi-device command processor stopped "
            f"(Processed: {self.commands_processed} commands)"
        )

# =====================================================
# Main Application
# =====================================================

def main():
    logging.info("=" * 60)
    logging.info("Multi-Device ESP-NOW Gateway Data Collector")
    logging.info("Binary Protocol with Dynamic Device Registration")
    logging.info("=" * 60)

    # Initialize components
    db_manager = None
    serial_receiver = None
    device_registry = None
    handshake_manager = None
    data_handler = None
    command_processor = None
    command_queue = None
    api_thread = None

    try:
        # Connect to database
        logging.info("Connecting to database...")
        db_manager = DatabaseManager(DB_CONFIG)

        # Open serial port (binary protocol)
        logging.info(f"Opening serial port {SERIAL_CONFIG['port']} (binary mode)...")
        serial_receiver = BinarySerialReceiver(
            SERIAL_CONFIG['port'],
            SERIAL_CONFIG['baudrate']
        )

        # Create device registry
        logging.info("Initializing device registry...")
        device_registry = DeviceRegistry(db_manager)

        # Create handshake manager
        logging.info("Initializing handshake manager...")
        handshake_manager = HandshakeManager(
            device_registry=device_registry,
            serial_sender=serial_receiver.send_frame
        )

        # Create multi-device buffered handler
        logging.info("Initializing multi-device data handler...")
        data_handler = MultiDeviceBufferedHandler(
            db_manager=db_manager,
            device_registry=device_registry,
            insert_interval=1.0
        )
        data_handler.start()

        # Create command queue
        logging.info("Initializing command queue...")
        command_queue = Queue(maxsize=API_CONFIG['max_queue_size'])

        # Create multi-device command processor
        logging.info("Starting multi-device command processor...")
        command_processor = MultiDeviceCommandProcessor(
            serial_receiver, command_queue, device_registry
        )
        command_processor.start()

        # Initialize Flask API
        logging.info("Initializing Flask REST API...")
        command_api.initialize_api(
            command_queue,
            host=API_CONFIG['host'],
            port=API_CONFIG['port'],
            max_queue_size=API_CONFIG['max_queue_size']
        )

        # Start Flask API in separate thread
        logging.info(f"Starting Flask API on http://{API_CONFIG['host']}:{API_CONFIG['port']}...")
        api_thread = Thread(target=command_api.run_api, daemon=True)
        api_thread.start()
        time.sleep(1)

        logging.info("=" * 60)
        logging.info("HANDSHAKE PHASE - Waiting for device inventory...")
        logging.info("=" * 60)

        # Main loop
        last_stats_time = time.time()
        handshake_complete = False

        while True:
            # Read binary frame from serial
            msg_type, payload = serial_receiver.read_frame()

            if msg_type is None:
                # No data or invalid frame
                time.sleep(0.01)
                continue

            # Process frame based on handshake state
            if not handshake_complete:
                # Handshake phase
                handshake_complete = handshake_manager.process_message(msg_type, payload)

                if handshake_complete:
                    logging.info("=" * 60)
                    logging.info("STREAMING PHASE - Receiving sensor data...")
                    logging.info(f"Registered devices: {device_registry.get_device_count()}")
                    logging.info("=" * 60)

            else:
                # Data streaming phase
                if msg_type == BinaryProtocolParser.MSG_DATA:
                    # Sensor data message
                    mac = payload.get('mac')
                    sensors = payload.get('sensors', {})

                    if mac and sensors:
                        # Add to buffer
                        success = data_handler.add_reading(mac, sensors)

                        if success:
                            device_info = device_registry.get_device_info(mac)
                            device_name = device_info.get('name', 'Unknown') if device_info else 'Unknown'

                            # Format sensor readings for display
                            sensor_str = ', '.join([f"{k}={v:.1f}" for k, v in sensors.items()])
                            print(f"[DATA] {device_name} ({mac}): {sensor_str}")

                elif msg_type == BinaryProtocolParser.MSG_ERROR:
                    # Error message from gateway
                    mac = payload.get('mac', 'UNKNOWN')
                    error_code = payload.get('error_code', 0)
                    message = payload.get('message', 'No message')

                    logging.warning(f"[GATEWAY ERROR] Device {mac}: Code {error_code} - {message}")

                elif msg_type == BinaryProtocolParser.MSG_CMD_ACK:
                    # Command acknowledgment
                    mac = payload.get('mac', 'UNKNOWN')
                    status = payload.get('status', 'unknown')
                    logging.info(f"[CMD ACK] Device {mac}: {status}")

                elif msg_type == BinaryProtocolParser.MSG_DEVICE_INVENTORY:
                    # Hot-plug: new device appeared
                    logging.info("[HOT-PLUG] New device inventory received during streaming")
                    handshake_manager.process_message(msg_type, payload)

                elif msg_type == BinaryProtocolParser.MSG_SENSOR_INVENTORY:
                    # Hot-plug: new sensor inventory
                    logging.info("[HOT-PLUG] New sensor inventory received during streaming")
                    handshake_manager.process_message(msg_type, payload)

            # Print statistics every 30 seconds
            if time.time() - last_stats_time > 30:
                global_stats = data_handler.get_global_stats()
                registry_stats = device_registry.get_statistics()

                logging.info("=" * 60)
                logging.info("STATISTICS")
                logging.info(f"  Devices: {registry_stats['current_count']} registered")
                logging.info(f"  Readings: {global_stats['total_received']} received, "
                            f"{global_stats['total_inserted']} inserted")
                logging.info(f"  Errors: {global_stats['total_errors']}")
                logging.info(f"  Commands: {command_processor.commands_processed} sent")
                logging.info(f"  Uptime: {global_stats['uptime_seconds']:.1f}s")
                logging.info("=" * 60)

                last_stats_time = time.time()

            # Small delay
            time.sleep(0.01)

    except KeyboardInterrupt:
        logging.info("\n[STOP] Stopped by user (Ctrl+C)")

    except Exception as e:
        logging.error(f"[ERROR] Fatal error: {e}", exc_info=True)

    finally:
        # Cleanup
        logging.info("Shutting down...")

        # Stop command processor
        if command_processor:
            command_processor.stop()

        # Stop data handler
        if data_handler:
            data_handler.stop()
            time.sleep(1.5)

        # Close serial port
        if serial_receiver:
            serial_receiver.close()

        # Close database
        if db_manager:
            db_manager.close()

        # Print final statistics
        if data_handler and device_registry:
            logging.info("=" * 60)
            logging.info("FINAL STATISTICS")
            logging.info(f"  Devices: {device_registry.get_device_count()} registered")

            global_stats = data_handler.get_global_stats()
            logging.info(f"  Readings: {global_stats['total_received']} received, "
                        f"{global_stats['total_inserted']} inserted")
            logging.info(f"  Errors: {global_stats['total_errors']}")

            if command_processor:
                logging.info(f"  Commands: {command_processor.commands_processed} sent")

            logging.info("=" * 60)

        logging.info("[OK] Shutdown complete")

# =====================================================
# Entry Point
# =====================================================

if __name__ == "__main__":
    main()
