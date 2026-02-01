"""
Serial Sensor Receiver with MySQL Database Integration
Reads sensor data and inserts to database every second
Includes Flask REST API for sending commands to ESP32
"""

import serial
import pymysql
import time
from datetime import datetime
from threading import Thread, Lock
import logging
from queue import Queue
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
    'port': 'COM7',
    'baudrate': 115200,
    'timeout': 1
}

# Device ID for this sensor (change this for each device)
DEVICE_ID = 1

# Command API Configuration
API_CONFIG = {
    'host': '127.0.0.1',  # Localhost only for security
    'port': 5000,          # Flask API port
    'max_queue_size': 100  # Maximum pending commands
}

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('sensor_receiver.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)

# Fix Windows console encoding
import sys
if sys.platform == 'win32':
    import os
    os.system('chcp 65001 > nul')  # Set UTF-8 encoding

# =====================================================
# Database Manager Class
# =====================================================

class DatabaseManager:
    def __init__(self, config):
        self.config = config
        self.connection = None
        self.connect()

    def connect(self):
        """Establish database connection"""
        try:
            self.connection = pymysql.connect(**self.config)
            logging.info("[OK] Database connected successfully")
            return True
        except Exception as e:
            logging.error(f"[ERROR] Database connection failed: {e}")
            return False

    def reconnect(self):
        """Reconnect if connection is lost"""
        try:
            if self.connection:
                self.connection.close()
            return self.connect()
        except Exception as e:
            logging.error(f"✗ Reconnection failed: {e}")
            return False

    def register_device(self, mac, name, device_type, is_gateway=False):
        """
        Auto-register device if not exists

        Args:
            mac: MAC address as "AA:BB:CC:DD:EE:FF"
            name: Human-readable device name
            device_type: Device type identifier
            is_gateway: Whether this device is the gateway

        Returns:
            (device_id, is_new) tuple:
            - device_id: Database device ID, or None on failure
            - is_new: True if newly registered, False if already exists
        """
        try:
            # Check connection
            if not self.connection or not self.connection.open:
                logging.warning("Connection lost, reconnecting...")
                if not self.reconnect():
                    return (None, False)

            with self.connection.cursor() as cursor:
                # Check if device exists
                sql_check = "SELECT device_id FROM device WHERE device_mac = %s"
                cursor.execute(sql_check, (mac,))
                result = cursor.fetchone()

                if result:
                    # Device exists - update last_seen
                    device_id = result[0]
                    sql_update = "UPDATE device SET last_seen = NOW() WHERE device_mac = %s"
                    cursor.execute(sql_update, (mac,))
                    self.connection.commit()
                    return (device_id, False)
                else:
                    # Insert new device
                    sql_insert = """
                        INSERT INTO device (device_mac, device_name, device_type, is_gateway, last_seen)
                        VALUES (%s, %s, %s, %s, NOW())
                    """
                    cursor.execute(sql_insert, (mac, name, device_type, is_gateway))
                    self.connection.commit()
                    return (cursor.lastrowid, True)

        except Exception as e:
            logging.error(f"[ERROR] Device registration failed for {mac}: {e}")
            self.connection.rollback()
            return (None, False)

    def update_device_last_seen(self, mac):
        """
        Update last_seen timestamp for device

        Args:
            mac: MAC address as "AA:BB:CC:DD:EE:FF"

        Returns:
            True on success, False on failure
        """
        try:
            # Check connection
            if not self.connection or not self.connection.open:
                logging.warning("Connection lost, reconnecting...")
                if not self.reconnect():
                    return False

            with self.connection.cursor() as cursor:
                sql_update = "UPDATE device SET last_seen = NOW() WHERE device_mac = %s"
                cursor.execute(sql_update, (mac,))
                self.connection.commit()
                return True

        except Exception as e:
            logging.error(f"[ERROR] Failed to update last_seen for {mac}: {e}")
            self.connection.rollback()
            return False

    def insert_reading(self, device_id, sensor_data, timestamp=None):
        """
        Insert multi-sensor reading for a device

        Args:
            device_id: Database device ID
            sensor_data: Dictionary of sensor readings
                        e.g., {'Temperature': 25.0, 'Vibration': 150.0}
                        OR for backward compatibility: (temperature, vibration) tuple
            timestamp: datetime object or None (uses now)

        Returns:
            True on success, False on failure
        """
        if timestamp is None:
            timestamp = datetime.now()

        # Backward compatibility: convert tuple to dict
        if isinstance(sensor_data, tuple):
            temperature, vibration = sensor_data
            sensor_data = {'Temperature': temperature, 'Vibration': vibration}

        try:
            # Check connection
            if not self.connection or not self.connection.open:
                logging.warning("Connection lost, reconnecting...")
                if not self.reconnect():
                    return False

            with self.connection.cursor() as cursor:
                # Step 1: Insert Measurement record
                sql_measurement = """
                    INSERT INTO measurement (device_id, timestamp)
                    VALUES (%s, %s)
                """
                cursor.execute(sql_measurement, (device_id, timestamp))
                measurement_id = cursor.lastrowid

                # Step 2: Insert all SensorReading records
                sql_reading = """
                    INSERT INTO sensorreading (measurement_id, sensor_type, value)
                    VALUES (%s, %s, %s)
                """
                for sensor_type, value in sensor_data.items():
                    cursor.execute(sql_reading, (measurement_id, sensor_type, float(value)))

            self.connection.commit()
            return True

        except Exception as e:
            logging.error(f"[ERROR] Error inserting reading for device {device_id}: {e}")
            self.connection.rollback()
            return False

    def close(self):
        """Close database connection"""
        if self.connection:
            self.connection.close()
            logging.info("Database connection closed")

# =====================================================
# Serial Sensor Receiver Class
# =====================================================

class SerialSensorReceiver:
    def __init__(self, port: str, baudrate: int = 115200):
        """
        Initialize serial connection with command writing capability.

        Args:
            port: Serial port name (e.g., 'COM6')
            baudrate: Communication speed (default: 115200)
        """
        try:
            self.ser = serial.Serial(port, baudrate, timeout=1)
            self.write_lock = Lock()  # Mutex for thread-safe serial writes
            logging.info(f"[OK] Serial port {port} opened at {baudrate} baud")
        except Exception as e:
            logging.error(f"[ERROR] Failed to open serial port: {e}")
            raise

    def read(self):
        """
        Read one line from serial port.

        Parses sensor data in format "temperature vibration".

        Returns:
            Tuple of (temperature, vibration) or None if invalid data
        """
        try:
            line = self.ser.readline().decode(errors="ignore").strip()
            if not line:
                return None

            parts = line.split()
            if len(parts) != 2:
                return None

            try:
                temperature = int(parts[0])
                vibration = int(parts[1])
                return temperature, vibration
            except ValueError:
                return None

        except Exception as e:
            logging.error(f"[ERROR] Error reading serial: {e}")
            return None

    def write_command(self, command: str) -> bool:
        """
        Write command to ESP32 via serial port.

        Thread-safe method that uses mutex lock to prevent conflicts with reading.
        Commands are sent with newline terminator for ESP32 parsing.

        Args:
            command: Command string to send ('on', 'off', 'reset')

        Returns:
            True if command sent successfully, False otherwise
        """
        try:
            with self.write_lock:
                # Add newline and encode to bytes
                command_bytes = (command + '\n').encode('utf-8')

                # Write to serial port with timeout
                self.ser.write(command_bytes)
                self.ser.flush()  # Ensure data is sent immediately

                logging.info(f"[CMD] Command sent to ESP32: {command}")
                return True

        except Exception as e:
            logging.error(f"[ERROR] Failed to send command '{command}': {e}")
            return False

    def close(self):
        """Close serial connection"""
        if self.ser and self.ser.is_open:
            self.ser.close()
            logging.info("Serial port closed")

# =====================================================
# Command Processor Class
# =====================================================

class CommandProcessor:
    def __init__(self, serial_receiver, command_queue):
        """
        Initialize command processor with serial receiver and command queue.

        Args:
            serial_receiver: SerialSensorReceiver instance for sending commands
            command_queue: Thread-safe Queue containing commands to process
        """
        self.serial_receiver = serial_receiver
        self.command_queue = command_queue
        self.running = False
        self.worker_thread = None
        self.commands_processed = 0

    def _process_commands(self):
        """
        Background thread worker that processes commands from queue.

        Continuously polls the command queue and sends commands to ESP32.
        Runs until stopped via stop() method.
        """
        logging.info("[OK] Command processor thread started")

        while self.running:
            try:
                # Wait for command with timeout to allow checking running flag
                command = self.command_queue.get(timeout=1)

                # Send command to serial port
                success = self.serial_receiver.write_command(command)

                if success:
                    self.commands_processed += 1
                    logging.info(f"[OK] Command processed: {command} (Total: {self.commands_processed})")
                else:
                    logging.warning(f"[WARN] Failed to process command: {command}")

                # Mark task as done
                self.command_queue.task_done()

            except Exception as e:
                # Empty queue or timeout - continue waiting
                if "Empty" not in str(e):
                    logging.error(f"[INFO] No Command Sent {e}")

        logging.info("Command processor thread stopped")

    def start(self):
        """Start the command processing thread"""
        self.running = True
        self.worker_thread = Thread(target=self._process_commands, daemon=True)
        self.worker_thread.start()
        logging.info("[OK] Command processor started")

    def stop(self):
        """Stop the command processing thread"""
        self.running = False
        if self.worker_thread:
            self.worker_thread.join(timeout=2)
        logging.info(f"Command processor stopped (Processed: {self.commands_processed} commands)")

# =====================================================
# Buffered Data Handler
# =====================================================

class BufferedDataHandler:
    def __init__(self, db_manager, device_id, insert_interval=1.0):
        """
        Initialize buffered handler
        
        Args:
            db_manager: DatabaseManager instance
            device_id: Device ID for database
            insert_interval: Time between database inserts (seconds)
        """
        self.db_manager = db_manager
        self.device_id = device_id
        self.insert_interval = insert_interval
        
        # Buffer for storing readings
        self.latest_reading = None
        self.buffer_lock = Lock()
        
        # Statistics
        self.readings_received = 0
        self.readings_inserted = 0
        self.last_insert_time = time.time()
        
        # Control flags
        self.running = False
        self.insert_thread = None
    
    def add_reading(self, temperature, vibration):
        """Add reading to buffer (called on each serial read)"""
        with self.buffer_lock:
            self.latest_reading = {
                'temperature': temperature,
                'vibration': vibration,
                'timestamp': datetime.now()
            }
            self.readings_received += 1
    
    def _insert_worker(self):
        """Background thread that inserts data every second"""
        while self.running:
            time.sleep(self.insert_interval)
            
            # Get latest reading from buffer
            with self.buffer_lock:
                if self.latest_reading is None:
                    continue  # No new data to insert
                
                reading = self.latest_reading.copy()
                self.latest_reading = None  # Clear buffer after copying
            
            # Insert to database
            success = self.db_manager.insert_reading(
                self.device_id,
                reading['temperature'],
                reading['vibration'],
                reading['timestamp']
            )
            
            if success:
                self.readings_inserted += 1
                elapsed = time.time() - self.last_insert_time
                self.last_insert_time = time.time()
                
                logging.info(
                    f"[OK] Inserted: Temp={reading['temperature']}C, "
                    f"Vib={reading['vibration']} mm/s "
                    f"(Total: {self.readings_inserted}, Rate: {elapsed:.2f}s)"
                )
            else:
                logging.warning("[WARN] Failed to insert reading")
    
    def start(self):
        """Start the background insert thread"""
        self.running = True
        self.insert_thread = Thread(target=self._insert_worker, daemon=True)
        self.insert_thread.start()
        logging.info(f"[OK] Insert worker started (interval: {self.insert_interval}s)")
    
    def stop(self):
        """Stop the background insert thread"""
        self.running = False
        if self.insert_thread:
            self.insert_thread.join(timeout=2)
        logging.info("Insert worker stopped")
    
    def get_statistics(self):
        """Get statistics about readings"""
        return {
            'received': self.readings_received,
            'inserted': self.readings_inserted,
            'buffered': 1 if self.latest_reading else 0
        }

# =====================================================
# Main Application
# =====================================================

def main():
    logging.info("=" * 60)
    logging.info("Serial Sensor Receiver with Database Integration")
    logging.info("ESP32 Command API with Flask")
    logging.info("=" * 60)

    # Initialize components
    db_manager = None
    receiver = None
    handler = None
    command_processor = None
    api_thread = None
    command_queue = None

    try:
        # Connect to database
        logging.info("Connecting to database...")
        db_manager = DatabaseManager(DB_CONFIG)

        # Open serial port
        logging.info(f"Opening serial port {SERIAL_CONFIG['port']}...")
        receiver = SerialSensorReceiver(
            SERIAL_CONFIG['port'],
            SERIAL_CONFIG['baudrate']
        )

        # Create buffered handler (inserts every 1 second)
        handler = BufferedDataHandler(
            db_manager=db_manager,
            device_id=DEVICE_ID,
            insert_interval=1.0  # Insert every 1 second
        )

        # Start background insert worker
        handler.start()

        # Create command queue for Flask API communication
        logging.info("Initializing command queue...")
        command_queue = Queue(maxsize=API_CONFIG['max_queue_size'])

        # Create command processor
        logging.info("Starting command processor...")
        command_processor = CommandProcessor(receiver, command_queue)
        command_processor.start()

        # Initialize Flask API with command queue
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

        # Give Flask time to start
        time.sleep(1)

        logging.info("=" * 60)
        logging.info("System ready! All components running:")
        logging.info(f"  - Data collection: Active on {SERIAL_CONFIG['port']}")
        logging.info(f"  - Database inserts: Every 1 second")
        logging.info(f"  - Flask API: http://{API_CONFIG['host']}:{API_CONFIG['port']}")
        logging.info(f"  - Command queue: Ready (max {API_CONFIG['max_queue_size']} commands)")
        logging.info("Press Ctrl+C to stop")
        logging.info("=" * 60)
        
        # Main loop - read from serial continuously
        last_stats_time = time.time()
        
        while True:
            # Read sensor data
            data = receiver.read()
            
            if data:
                temperature, vibration = data
                
                # Print to console (real-time feedback)
                print(f"[DATA] Received: Temp={temperature}C, Vib={vibration} mm/s")
                
                # Add to buffer (will be inserted every 1 second)
                handler.add_reading(temperature, vibration)
            
            # Print statistics every 10 seconds
            if time.time() - last_stats_time > 10:
                stats = handler.get_statistics()
                logging.info(
                    f"[STATS] Received: {stats['received']}, "
                    f"Inserted: {stats['inserted']}, "
                    f"Buffered: {stats['buffered']}"
                )
                last_stats_time = time.time()
            
            # Small delay to prevent CPU spinning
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
        if handler:
            handler.stop()
            # Give time for last insert
            time.sleep(1.5)

        # Close serial port
        if receiver:
            receiver.close()

        # Close database connection
        if db_manager:
            db_manager.close()

        # Flask API thread is daemon, will stop automatically
        logging.info("[OK] Shutdown complete")

# =====================================================
# Entry Point
# =====================================================

if __name__ == "__main__":
    main()