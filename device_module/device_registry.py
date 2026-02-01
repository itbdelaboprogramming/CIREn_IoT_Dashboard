"""
Device Registry for Multi-Device ESP-NOW Gateway
Manages device registration, MAC-to-ID mapping, and sensor type validation
"""

import logging
from threading import Lock
from typing import Dict, List, Tuple, Optional


class DeviceRegistry:
    """
    Manages device registration and MAC-to-ID mapping

    Thread-safe registry for tracking connected devices and their sensor configurations.
    Provides device auto-registration and sensor type validation.
    """

    def __init__(self, db_manager):
        """
        Initialize device registry

        Args:
            db_manager: DatabaseManager instance for device registration
        """
        self.db_manager = db_manager
        self.lock = Lock()

        # MAC address to device_id mapping
        # {"AA:BB:CC:DD:EE:01": device_id, ...}
        self.mac_to_id: Dict[str, int] = {}

        # Reverse mapping: device_id to MAC address
        # {device_id: "AA:BB:CC:DD:EE:01", ...}
        self.id_to_mac: Dict[int, str] = {}

        # Device sensor type inventory
        # {"AA:BB:CC:DD:EE:01": ["Temperature", "Vibration", "RPM"], ...}
        self.device_sensors: Dict[str, List[str]] = {}

        # Device metadata cache
        # {"AA:BB:CC:DD:EE:01": {"name": "Main Pump", "type": "Type A", "is_gateway": False}, ...}
        self.device_info: Dict[str, Dict[str, any]] = {}

        # Statistics
        self.registration_stats = {
            'total_registered': 0,
            'auto_registered': 0,
            'existing_devices': 0
        }

        logging.info("DeviceRegistry initialized")

    def register_device(self, mac: str, name: str, device_type: str, is_gateway: bool = False) -> Tuple[Optional[int], bool]:
        """
        Register device in database and update local cache

        Auto-registers new devices or updates existing device timestamps.
        Thread-safe operation.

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
        with self.lock:
            # Check cache first
            if mac in self.mac_to_id:
                device_id = self.mac_to_id[mac]
                logging.debug(f"Device {mac} already in cache with ID {device_id}")

                # Update last_seen timestamp in database
                self.db_manager.update_device_last_seen(mac)

                self.registration_stats['existing_devices'] += 1
                return (device_id, False)

            # Not in cache - query/register in database
            device_id, is_new = self.db_manager.register_device(mac, name, device_type, is_gateway)

            if device_id is None:
                logging.error(f"Failed to register device {mac} in database")
                return (None, False)

            # Update cache
            self.mac_to_id[mac] = device_id
            self.id_to_mac[device_id] = mac
            self.device_info[mac] = {
                'name': name,
                'type': device_type,
                'is_gateway': is_gateway
            }

            # Update statistics
            self.registration_stats['total_registered'] += 1
            if is_new:
                self.registration_stats['auto_registered'] += 1
                logging.info(f"NEW device registered: {name} ({mac}) -> ID {device_id}")
            else:
                self.registration_stats['existing_devices'] += 1
                logging.info(f"Existing device loaded: {name} ({mac}) -> ID {device_id}")

            return (device_id, is_new)

    def register_sensors(self, mac: str, sensor_types: List[str]) -> bool:
        """
        Store sensor type inventory for a device

        Args:
            mac: MAC address as "AA:BB:CC:DD:EE:FF"
            sensor_types: List of sensor type names (e.g., ["Temperature", "Vibration"])

        Returns:
            True on success, False if device not registered
        """
        with self.lock:
            # Verify device is registered
            if mac not in self.mac_to_id:
                logging.error(f"Cannot register sensors for unknown device {mac}")
                return False

            # Store sensor types
            self.device_sensors[mac] = sensor_types.copy()

            device_name = self.device_info.get(mac, {}).get('name', 'Unknown')
            logging.info(f"Sensors registered for {device_name} ({mac}): {sensor_types}")

            return True

    def get_device_id(self, mac: str) -> Optional[int]:
        """
        Get device_id from MAC address

        Args:
            mac: MAC address as "AA:BB:CC:DD:EE:FF"

        Returns:
            Device ID, or None if not found
        """
        with self.lock:
            return self.mac_to_id.get(mac, None)

    def get_mac_by_id(self, device_id: int) -> Optional[str]:
        """
        Reverse lookup: device_id -> MAC address

        Args:
            device_id: Database device ID

        Returns:
            MAC address, or None if not found
        """
        with self.lock:
            return self.id_to_mac.get(device_id, None)

    def get_device_info(self, mac: str) -> Optional[Dict[str, any]]:
        """
        Get device metadata

        Args:
            mac: MAC address as "AA:BB:CC:DD:EE:FF"

        Returns:
            Device info dict with 'name', 'type', 'is_gateway', or None if not found
        """
        with self.lock:
            return self.device_info.get(mac, None)

    def get_sensor_types(self, mac: str) -> Optional[List[str]]:
        """
        Get registered sensor types for a device

        Args:
            mac: MAC address as "AA:BB:CC:DD:EE:FF"

        Returns:
            List of sensor type names, or None if not found
        """
        with self.lock:
            return self.device_sensors.get(mac, None)

    def validate_sensor(self, mac: str, sensor_type: str, auto_register: bool = True) -> bool:
        """
        Check if sensor type is valid for this device

        Validates sensor type against registered inventory. If auto_register is True,
        automatically adds unexpected sensor types to the inventory.

        Args:
            mac: MAC address as "AA:BB:CC:DD:EE:FF"
            sensor_type: Sensor type name to validate
            auto_register: Whether to auto-register unexpected sensor types

        Returns:
            True if valid or auto-registered, False otherwise
        """
        with self.lock:
            if mac not in self.device_sensors:
                # Unknown device or no sensor inventory received
                if auto_register:
                    logging.warning(
                        f"No sensor inventory for {mac}, auto-accepting '{sensor_type}'"
                    )
                    return True
                else:
                    logging.error(f"No sensor inventory for {mac}, rejecting '{sensor_type}'")
                    return False

            expected_sensors = self.device_sensors[mac]

            if sensor_type in expected_sensors:
                # Known sensor type
                return True
            else:
                # Unexpected sensor type
                if auto_register:
                    self.device_sensors[mac].append(sensor_type)
                    device_name = self.device_info.get(mac, {}).get('name', 'Unknown')
                    logging.warning(
                        f"Auto-registering unexpected sensor '{sensor_type}' "
                        f"for {device_name} ({mac})"
                    )
                    return True
                else:
                    logging.error(
                        f"Unexpected sensor type '{sensor_type}' for {mac}, "
                        f"expected: {expected_sensors}"
                    )
                    return False

    def get_all_devices(self) -> Dict[str, int]:
        """
        Get all registered devices

        Returns:
            Dictionary mapping MAC addresses to device IDs
        """
        with self.lock:
            return self.mac_to_id.copy()

    def get_device_count(self) -> int:
        """
        Get total number of registered devices

        Returns:
            Number of registered devices
        """
        with self.lock:
            return len(self.mac_to_id)

    def get_statistics(self) -> Dict[str, any]:
        """
        Get registration statistics

        Returns:
            Dictionary with registration stats including:
            - total_registered: Total devices ever registered
            - auto_registered: Devices auto-registered (new)
            - existing_devices: Devices already in database
            - current_count: Current number of devices
        """
        with self.lock:
            stats = self.registration_stats.copy()
            stats['current_count'] = len(self.mac_to_id)
            return stats

    def clear_cache(self):
        """
        Clear all cached data (for testing or reset)

        WARNING: This only clears the in-memory cache, not the database.
        """
        with self.lock:
            self.mac_to_id.clear()
            self.id_to_mac.clear()
            self.device_sensors.clear()
            self.device_info.clear()
            logging.warning("DeviceRegistry cache cleared")

    def is_device_registered(self, mac: str) -> bool:
        """
        Check if device is registered

        Args:
            mac: MAC address as "AA:BB:CC:DD:EE:FF"

        Returns:
            True if device is registered, False otherwise
        """
        with self.lock:
            return mac in self.mac_to_id

    def get_gateway_mac(self) -> Optional[str]:
        """
        Get MAC address of the gateway device

        Returns:
            Gateway MAC address, or None if no gateway registered
        """
        with self.lock:
            for mac, info in self.device_info.items():
                if info.get('is_gateway', False):
                    return mac
            return None

    def __repr__(self) -> str:
        """String representation for debugging"""
        with self.lock:
            return (
                f"DeviceRegistry(devices={len(self.mac_to_id)}, "
                f"registered={self.registration_stats['total_registered']}, "
                f"new={self.registration_stats['auto_registered']})"
            )
