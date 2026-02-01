"""
Handshake Manager for ESP-NOW Gateway Startup Protocol
Implements state machine for device discovery and sensor inventory handshake
"""

import logging
from typing import Dict, Set, Any, Optional
from binary_protocol import BinaryProtocolParser


class HandshakeManager:
    """
    Manages startup handshake state machine

    State flow:
    WAITING_INVENTORY → WAITING_SENSORS → VALIDATING → COMPLETE

    The handshake ensures all devices and their sensor types are registered
    before streaming begins.
    """

    # State constants
    STATE_WAITING_INVENTORY = "WAITING_INVENTORY"
    STATE_WAITING_SENSORS = "WAITING_SENSORS"
    STATE_VALIDATING = "VALIDATING"
    STATE_COMPLETE = "COMPLETE"

    def __init__(self, device_registry, serial_sender):
        """
        Initialize handshake manager

        Args:
            device_registry: DeviceRegistry instance for device management
            serial_sender: Callable that sends binary frames to serial port
                          Signature: serial_sender(frame_bytes: bytes) -> bool
        """
        self.device_registry = device_registry
        self.serial_sender = serial_sender

        # Current state
        self.state = self.STATE_WAITING_INVENTORY

        # Track expected devices during handshake
        self.expected_macs: Set[str] = set()

        # Track which devices have sent sensor inventory
        self.received_sensor_macs: Set[str] = set()

        # Statistics
        self.handshake_stats = {
            'devices_expected': 0,
            'devices_registered': 0,
            'sensors_received': 0,
            'acks_sent': 0
        }

        logging.info("HandshakeManager initialized - State: WAITING_INVENTORY")

    def process_message(self, msg_type: int, payload: Dict[str, Any]) -> bool:
        """
        Process handshake message and update state

        Args:
            msg_type: Binary protocol message type
            payload: Parsed message payload dictionary

        Returns:
            True when handshake is complete, False otherwise
        """
        if msg_type == BinaryProtocolParser.MSG_DEVICE_INVENTORY:
            return self._handle_device_inventory(payload)

        elif msg_type == BinaryProtocolParser.MSG_SENSOR_INVENTORY:
            return self._handle_sensor_inventory(payload)

        elif msg_type == BinaryProtocolParser.MSG_HANDSHAKE_COMPLETE:
            return self._handle_handshake_complete(payload)

        else:
            # Ignore other message types during handshake
            logging.debug(f"Ignoring message type 0x{msg_type:02X} during handshake")
            return False

    def _handle_device_inventory(self, payload: Dict[str, Any]) -> bool:
        """
        Process DEVICE_INVENTORY message

        Registers all devices from gateway and sends ACK for each.

        Args:
            payload: Parsed DEVICE_INVENTORY payload

        Returns:
            False (handshake not complete yet)
        """
        if self.state != self.STATE_WAITING_INVENTORY:
            logging.warning(
                f"Received DEVICE_INVENTORY in state {self.state}, expected {self.STATE_WAITING_INVENTORY}"
            )
            # Allow re-processing in case of gateway restart
            if self.state == self.STATE_COMPLETE:
                logging.info("Gateway restarted - re-processing device inventory")
                self._reset_handshake()

        devices = payload.get('devices', [])

        if len(devices) == 0:
            logging.warning("Received empty DEVICE_INVENTORY")
            return False

        logging.info(f"Received DEVICE_INVENTORY with {len(devices)} devices")

        # Register each device
        for device in devices:
            mac = device['mac']
            name = device['name']
            device_type = device['type']

            # Add to expected MACs
            self.expected_macs.add(mac)

            # Register device
            device_id, is_new = self.device_registry.register_device(
                mac=mac,
                name=name,
                device_type=device_type,
                is_gateway=False  # Peer devices are not gateways
            )

            if device_id is None:
                logging.error(f"Failed to register device {mac}, skipping ACK")
                continue

            # Send ACK back to gateway
            success = self._send_ack(mac, device_id)
            if success:
                self.handshake_stats['acks_sent'] += 1
                self.handshake_stats['devices_registered'] += 1

        # Update statistics
        self.handshake_stats['devices_expected'] = len(self.expected_macs)

        # Transition to next state
        self.state = self.STATE_WAITING_SENSORS
        logging.info(
            f"State transition: {self.STATE_WAITING_INVENTORY} → {self.STATE_WAITING_SENSORS}"
        )
        logging.info(f"Expecting sensor inventories for {len(self.expected_macs)} devices")

        return False

    def _handle_sensor_inventory(self, payload: Dict[str, Any]) -> bool:
        """
        Process SENSOR_INVENTORY message

        Registers sensor types for a device.

        Args:
            payload: Parsed SENSOR_INVENTORY payload

        Returns:
            False during processing, may trigger START_STREAMING
        """
        if self.state not in [self.STATE_WAITING_SENSORS, self.STATE_VALIDATING]:
            logging.warning(
                f"Received SENSOR_INVENTORY in state {self.state}, "
                f"expected {self.STATE_WAITING_SENSORS}"
            )
            return False

        mac = payload.get('mac')
        sensors = payload.get('sensors', [])

        if mac is None:
            logging.error("SENSOR_INVENTORY missing MAC address")
            return False

        if mac not in self.expected_macs:
            logging.warning(f"Received sensor inventory for unexpected device: {mac}")
            # Allow it anyway (might be hot-plugged device)
            self.expected_macs.add(mac)

        # Register sensors for this device
        success = self.device_registry.register_sensors(mac, sensors)

        if not success:
            logging.error(f"Failed to register sensors for {mac}")
            return False

        # Track that we received inventory for this device
        self.received_sensor_macs.add(mac)
        self.handshake_stats['sensors_received'] += 1

        device_info = self.device_registry.get_device_info(mac)
        device_name = device_info.get('name', 'Unknown') if device_info else 'Unknown'

        logging.info(
            f"Sensors received for {device_name} ({mac}): {sensors} "
            f"({len(self.received_sensor_macs)}/{len(self.expected_macs)})"
        )

        # Check if all devices have sent sensor inventory
        if self.received_sensor_macs >= self.expected_macs:
            self.state = self.STATE_VALIDATING
            logging.info(f"State transition: {self.STATE_WAITING_SENSORS} → {self.STATE_VALIDATING}")
            logging.info("All sensor inventories received, sending START_STREAMING")

            # Send START_STREAMING to gateway
            self._send_start_streaming()

            # Don't mark complete yet - wait for HANDSHAKE_COMPLETE from gateway

        return False

    def _handle_handshake_complete(self, payload: Dict[str, Any]) -> bool:
        """
        Process HANDSHAKE_COMPLETE message from gateway

        Marks handshake as complete and transitions to COMPLETE state.

        Args:
            payload: Parsed HANDSHAKE_COMPLETE payload

        Returns:
            True (handshake complete)
        """
        logging.info("Received HANDSHAKE_COMPLETE from gateway")

        self.state = self.STATE_COMPLETE

        # Log final statistics
        logging.info("=" * 60)
        logging.info("HANDSHAKE COMPLETE")
        logging.info(f"  Devices registered: {self.handshake_stats['devices_registered']}")
        logging.info(f"  Sensor inventories: {self.handshake_stats['sensors_received']}")
        logging.info(f"  ACKs sent: {self.handshake_stats['acks_sent']}")
        logging.info(f"  Total devices: {self.device_registry.get_device_count()}")
        logging.info("=" * 60)

        return True

    def _send_ack(self, mac: str, device_id: int) -> bool:
        """
        Send ACK_DEVICE to gateway

        Args:
            mac: Device MAC address
            device_id: Database device ID

        Returns:
            True on success, False on failure
        """
        try:
            frame = BinaryProtocolParser.encode_ack_device(mac, device_id)

            if not frame:
                logging.error(f"Failed to encode ACK for {mac}")
                return False

            success = self.serial_sender(frame)

            if success:
                logging.debug(f"Sent ACK_DEVICE for {mac} → device_id {device_id}")
            else:
                logging.error(f"Failed to send ACK for {mac}")

            return success

        except Exception as e:
            logging.error(f"Exception sending ACK for {mac}: {e}")
            return False

    def _send_start_streaming(self) -> bool:
        """
        Send START_STREAMING to gateway

        Returns:
            True on success, False on failure
        """
        try:
            frame = BinaryProtocolParser.encode_start_streaming()

            if not frame:
                logging.error("Failed to encode START_STREAMING")
                return False

            success = self.serial_sender(frame)

            if success:
                logging.info("Sent START_STREAMING to gateway")
            else:
                logging.error("Failed to send START_STREAMING")

            return success

        except Exception as e:
            logging.error(f"Exception sending START_STREAMING: {e}")
            return False

    def is_complete(self) -> bool:
        """
        Check if handshake is complete

        Returns:
            True if in COMPLETE state, False otherwise
        """
        return self.state == self.STATE_COMPLETE

    def get_state(self) -> str:
        """
        Get current handshake state

        Returns:
            Current state string
        """
        return self.state

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get handshake statistics

        Returns:
            Dictionary with handshake statistics
        """
        stats = self.handshake_stats.copy()
        stats['state'] = self.state
        stats['expected_macs'] = len(self.expected_macs)
        stats['received_macs'] = len(self.received_sensor_macs)
        return stats

    def _reset_handshake(self):
        """
        Reset handshake state (for gateway restart scenarios)

        Clears tracking sets but preserves device registry.
        """
        logging.warning("Resetting handshake state")

        self.state = self.STATE_WAITING_INVENTORY
        self.expected_macs.clear()
        self.received_sensor_macs.clear()

        # Reset statistics
        self.handshake_stats = {
            'devices_expected': 0,
            'devices_registered': 0,
            'sensors_received': 0,
            'acks_sent': 0
        }

    def handle_hot_plug(self, mac: str) -> bool:
        """
        Handle hot-plugged device after initial handshake

        This can be called when a new device appears mid-session.

        Args:
            mac: MAC address of newly discovered device

        Returns:
            True if device should be accepted, False otherwise
        """
        if self.state != self.STATE_COMPLETE:
            logging.debug(f"Hot-plug for {mac} ignored - handshake not complete")
            return False

        logging.info(f"Hot-plug detected for device {mac}")

        # Add to expected set for future tracking
        self.expected_macs.add(mac)

        # Device registration will be handled by normal flow
        return True

    def __repr__(self) -> str:
        """String representation for debugging"""
        return (
            f"HandshakeManager(state={self.state}, "
            f"expected={len(self.expected_macs)}, "
            f"received={len(self.received_sensor_macs)})"
        )
