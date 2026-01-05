"""
Serial Sensor Receiver with MySQL Database Integration
Reads sensor data and inserts to database every second
"""

import serial
import pymysql
import time
from datetime import datetime
from threading import Thread, Lock
import logging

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
    'port': 'COM6',
    'baudrate': 115200,
    'timeout': 1
}

# Device ID for this sensor (change this for each device)
DEVICE_ID = 1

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
    
    def insert_reading(self, device_id, temperature, vibration, timestamp=None):
        """Insert sensor reading into database"""
        if timestamp is None:
            timestamp = datetime.now()
        
        try:
            # Check connection
            if not self.connection or not self.connection.open:
                logging.warning("Connection lost, reconnecting...")
                if not self.reconnect():
                    return False
            
            with self.connection.cursor() as cursor:
                # Insert measurement record
                sql_measurement = """
                    INSERT INTO Measurement (device_id, timestamp) 
                    VALUES (%s, %s)
                """
                cursor.execute(sql_measurement, (device_id, timestamp))
                measurement_id = cursor.lastrowid
                
                # Insert temperature reading
                sql_temp = """
                    INSERT INTO SensorReading (measurement_id, sensor_type, value) 
                    VALUES (%s, 'Temperature', %s)
                """
                cursor.execute(sql_temp, (measurement_id, temperature))
                
                # Insert vibration reading
                sql_vib = """
                    INSERT INTO SensorReading (measurement_id, sensor_type, value) 
                    VALUES (%s, 'Vibration', %s)
                """
                cursor.execute(sql_vib, (measurement_id, vibration))
            
            self.connection.commit()
            return True
            
        except Exception as e:
            logging.error(f"[ERROR] Error inserting reading: {e}")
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
        """Initialize serial connection"""
        try:
            self.ser = serial.Serial(port, baudrate, timeout=1)
            logging.info(f"[OK] Serial port {port} opened at {baudrate} baud")
        except Exception as e:
            logging.error(f"[ERROR] Failed to open serial port: {e}")
            raise

    def read(self):
        """Read one line from serial port"""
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

    def close(self):
        """Close serial connection"""
        if self.ser and self.ser.is_open:
            self.ser.close()
            logging.info("Serial port closed")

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
    logging.info("=" * 60)
    
    # Initialize components
    db_manager = None
    receiver = None
    handler = None
    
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
        
        logging.info("=" * 60)
        logging.info("System ready! Reading sensors...")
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
        
        if handler:
            handler.stop()
            # Give time for last insert
            time.sleep(1.5)
        
        if receiver:
            receiver.close()
        
        if db_manager:
            db_manager.close()
        
        logging.info("[OK] Shutdown complete")

# =====================================================
# Entry Point
# =====================================================

if __name__ == "__main__":
    main()