"""
Multi-Device Buffered Data Handler
Manages per-device data buffering and batch database inserts
"""

import logging
import time
from threading import Thread, Lock
from datetime import datetime
from typing import Dict, Any, Optional


class MultiDeviceBufferedHandler:
    """
    Buffered data handler supporting multiple devices

    Maintains separate in-memory buffers for each device and performs
    batch database inserts every interval (default 1 second).
    Thread-safe with mutex-protected buffer access.
    """

    def __init__(self, db_manager, device_registry, insert_interval: float = 1.0):
        """
        Initialize multi-device buffered handler

        Args:
            db_manager: DatabaseManager instance for database operations
            device_registry: DeviceRegistry for device validation
            insert_interval: Batch insert interval in seconds (default: 1.0)
        """
        self.db_manager = db_manager
        self.device_registry = device_registry
        self.insert_interval = insert_interval

        # Separate buffer for each device
        # {device_id: {'sensor_data': {...}, 'timestamp': datetime, 'mac': '...', 'status': 'online'}}
        self.device_buffers: Dict[int, Dict[str, Any]] = {}
        self.buffer_lock = Lock()

        # Statistics per device
        # {device_id: {'received': count, 'inserted': count, 'errors': count, 'last_insert': datetime}}
        self.device_stats: Dict[int, Dict[str, Any]] = {}

        # Worker thread control
        self.running = False
        self.worker_thread: Optional[Thread] = None

        # Global statistics
        self.global_stats = {
            'total_received': 0,
            'total_inserted': 0,
            'total_errors': 0,
            'batches_processed': 0,
            'start_time': None
        }

        logging.info(
            f"MultiDeviceBufferedHandler initialized "
            f"(insert_interval={insert_interval}s)"
        )

    def start(self):
        """Start background insert worker thread"""
        if self.running:
            logging.warning("MultiDeviceBufferedHandler already running")
            return

        self.running = True
        self.global_stats['start_time'] = datetime.now()

        self.worker_thread = Thread(target=self._insert_worker, daemon=True)
        self.worker_thread.start()

        logging.info("MultiDeviceBufferedHandler worker thread started")

    def stop(self):
        """
        Stop worker thread and perform final flush

        Waits for worker to complete current batch before stopping.
        """
        if not self.running:
            logging.warning("MultiDeviceBufferedHandler not running")
            return

        logging.info("Stopping MultiDeviceBufferedHandler...")
        self.running = False

        if self.worker_thread:
            self.worker_thread.join(timeout=5.0)
            if self.worker_thread.is_alive():
                logging.warning("Worker thread did not stop gracefully")

        # Final flush of remaining data
        self._flush_all_buffers()

        logging.info("MultiDeviceBufferedHandler stopped")

    def add_reading(self, mac: str, sensor_data: Dict[str, float]) -> bool:
        """
        Add sensor reading from device identified by MAC

        Validates device and sensor types, then adds to buffer.

        Args:
            mac: MAC address as "AA:BB:CC:DD:EE:FF"
            sensor_data: Dictionary of sensor readings
                        e.g., {'Temperature': 25.0, 'Vibration': 150.0}

        Returns:
            True on success, False if validation fails
        """
        # Get device_id from MAC
        device_id = self.device_registry.get_device_id(mac)

        if not device_id:
            logging.error(f"Unknown device MAC: {mac}")
            return False

        # Validate and filter sensor types
        valid_sensors = {}
        for sensor_type, value in sensor_data.items():
            # Validate sensor type for this device
            if self.device_registry.validate_sensor(mac, sensor_type, auto_register=True):
                try:
                    valid_sensors[sensor_type] = float(value)
                except (ValueError, TypeError):
                    logging.warning(f"Invalid value for {sensor_type}: {value}")
            else:
                logging.warning(f"Unexpected sensor '{sensor_type}' for {mac}")

        if not valid_sensors:
            logging.error(f"No valid sensors in reading from {mac}")
            return False

        # Update buffer (thread-safe)
        with self.buffer_lock:
            self.device_buffers[device_id] = {
                'sensor_data': valid_sensors,
                'timestamp': datetime.now(),
                'mac': mac,
                'status': 'online'
            }

            # Initialize stats for new device
            if device_id not in self.device_stats:
                self.device_stats[device_id] = {
                    'received': 0,
                    'inserted': 0,
                    'errors': 0,
                    'last_insert': None
                }

            # Update statistics
            self.device_stats[device_id]['received'] += 1
            self.global_stats['total_received'] += 1

        return True

    def mark_device_offline(self, mac: str):
        """
        Mark device as offline (no more data expected)

        Args:
            mac: MAC address of device
        """
        device_id = self.device_registry.get_device_id(mac)

        if not device_id:
            logging.warning(f"Cannot mark unknown device offline: {mac}")
            return

        with self.buffer_lock:
            if device_id in self.device_buffers:
                self.device_buffers[device_id]['status'] = 'offline'

        device_info = self.device_registry.get_device_info(mac)
        device_name = device_info.get('name', 'Unknown') if device_info else 'Unknown'
        logging.info(f"Device {device_name} ({mac}) marked offline")

    def _insert_worker(self):
        """
        Background thread: insert all buffered devices every interval

        Copies buffers under lock, then performs inserts outside lock
        to minimize lock contention.
        """
        logging.info("Insert worker thread running")

        while self.running:
            time.sleep(self.insert_interval)

            # Copy buffers under lock
            with self.buffer_lock:
                if not self.device_buffers:
                    # No data to insert
                    continue

                buffers_snapshot = {
                    dev_id: data.copy()
                    for dev_id, data in self.device_buffers.items()
                    if data['status'] == 'online'
                }

                # Clear buffers after copying
                self.device_buffers.clear()

            if not buffers_snapshot:
                continue

            # Insert each device's data (outside lock to avoid blocking)
            batch_success = 0
            batch_errors = 0

            for device_id, buffer_data in buffers_snapshot.items():
                sensor_data = buffer_data['sensor_data']
                timestamp = buffer_data['timestamp']
                mac = buffer_data['mac']

                success = self.db_manager.insert_reading(device_id, sensor_data, timestamp)

                with self.buffer_lock:
                    if device_id in self.device_stats:
                        if success:
                            self.device_stats[device_id]['inserted'] += 1
                            self.device_stats[device_id]['last_insert'] = datetime.now()
                            batch_success += 1
                        else:
                            self.device_stats[device_id]['errors'] += 1
                            batch_errors += 1

                if not success:
                    logging.error(f"Failed to insert data for device {device_id} ({mac})")

            # Update global statistics
            with self.buffer_lock:
                self.global_stats['total_inserted'] += batch_success
                self.global_stats['total_errors'] += batch_errors
                self.global_stats['batches_processed'] += 1

            if batch_success > 0:
                logging.debug(
                    f"Batch insert: {batch_success} devices inserted, {batch_errors} errors"
                )

        logging.info("Insert worker thread stopped")

    def _flush_all_buffers(self):
        """
        Flush all remaining buffers to database

        Called during shutdown to ensure no data is lost.
        """
        with self.buffer_lock:
            if not self.device_buffers:
                logging.info("No buffered data to flush")
                return

            buffers_snapshot = {dev_id: data.copy() for dev_id, data in self.device_buffers.items()}

        logging.info(f"Flushing {len(buffers_snapshot)} buffered devices")

        for device_id, buffer_data in buffers_snapshot.items():
            sensor_data = buffer_data['sensor_data']
            timestamp = buffer_data['timestamp']

            success = self.db_manager.insert_reading(device_id, sensor_data, timestamp)

            if not success:
                logging.error(f"Failed to flush data for device {device_id}")

        logging.info("Buffer flush complete")

    def get_device_stats(self, device_id: int) -> Optional[Dict[str, Any]]:
        """
        Get statistics for specific device

        Args:
            device_id: Database device ID

        Returns:
            Statistics dictionary, or None if device not found
        """
        with self.buffer_lock:
            return self.device_stats.get(device_id, None)

    def get_all_stats(self) -> Dict[int, Dict[str, Any]]:
        """
        Get statistics for all devices

        Returns:
            Dictionary mapping device_id to statistics
        """
        with self.buffer_lock:
            return self.device_stats.copy()

    def get_global_stats(self) -> Dict[str, Any]:
        """
        Get global handler statistics

        Returns:
            Dictionary with global statistics including:
            - total_received: Total readings received
            - total_inserted: Total readings inserted
            - total_errors: Total insertion errors
            - batches_processed: Number of batch inserts
            - uptime: Time since start
            - active_devices: Number of devices currently buffered
        """
        with self.buffer_lock:
            stats = self.global_stats.copy()
            stats['active_devices'] = len(self.device_buffers)
            stats['tracked_devices'] = len(self.device_stats)

            if stats['start_time']:
                uptime = datetime.now() - stats['start_time']
                stats['uptime_seconds'] = uptime.total_seconds()
            else:
                stats['uptime_seconds'] = 0

            return stats

    def get_buffer_status(self) -> Dict[int, Dict[str, Any]]:
        """
        Get current buffer status for all devices

        Returns:
            Dictionary mapping device_id to buffer info:
            - sensor_count: Number of sensors in buffer
            - timestamp: When data was received
            - mac: Device MAC address
            - status: online/offline
        """
        with self.buffer_lock:
            status = {}
            for device_id, buffer_data in self.device_buffers.items():
                status[device_id] = {
                    'sensor_count': len(buffer_data.get('sensor_data', {})),
                    'timestamp': buffer_data.get('timestamp'),
                    'mac': buffer_data.get('mac'),
                    'status': buffer_data.get('status')
                }
            return status

    def clear_device_stats(self, device_id: int):
        """
        Clear statistics for specific device

        Args:
            device_id: Database device ID
        """
        with self.buffer_lock:
            if device_id in self.device_stats:
                self.device_stats[device_id] = {
                    'received': 0,
                    'inserted': 0,
                    'errors': 0,
                    'last_insert': None
                }
                logging.info(f"Cleared statistics for device {device_id}")

    def is_running(self) -> bool:
        """
        Check if worker thread is running

        Returns:
            True if running, False otherwise
        """
        return self.running

    def __repr__(self) -> str:
        """String representation for debugging"""
        with self.buffer_lock:
            return (
                f"MultiDeviceBufferedHandler("
                f"devices={len(self.device_stats)}, "
                f"buffered={len(self.device_buffers)}, "
                f"received={self.global_stats['total_received']}, "
                f"inserted={self.global_stats['total_inserted']})"
            )
