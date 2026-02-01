"""
Binary Protocol Parser for ESP-NOW Gateway Communication
Implements Type-Length-Value (TLV) frame structure for efficient serial communication

Frame Format:
[SYNC][TYPE][LENGTH_H][LENGTH_L][PAYLOAD...][CHECKSUM]
- SYNC: 0xAA (1 byte) - frame start marker
- TYPE: 1 byte - message type identifier
- LENGTH: 2 bytes (uint16, little-endian) - payload length
- PAYLOAD: variable length (0-65535 bytes)
- CHECKSUM: 1 byte - XOR of all payload bytes
"""

import struct
import logging
from typing import Tuple, Dict, List, Optional, Any


class BinaryProtocolParser:
    """Parse and encode binary TLV protocol frames"""

    # Frame structure constants
    SYNC_BYTE = 0xAA
    HEADER_SIZE = 4  # SYNC + TYPE + LENGTH (2 bytes)
    CHECKSUM_SIZE = 1
    MIN_FRAME_SIZE = HEADER_SIZE + CHECKSUM_SIZE  # 5 bytes

    # Message types
    MSG_DEVICE_INVENTORY = 0x01
    MSG_SENSOR_INVENTORY = 0x02
    MSG_HANDSHAKE_COMPLETE = 0x03
    MSG_ACK_DEVICE = 0x04
    MSG_START_STREAMING = 0x05
    MSG_DATA = 0x10
    MSG_COMMAND = 0x20
    MSG_CMD_ACK = 0x21
    MSG_ERROR = 0xFF

    @staticmethod
    def calculate_checksum(payload_bytes: bytes) -> int:
        """
        Calculate XOR checksum of payload bytes

        Args:
            payload_bytes: Raw payload data

        Returns:
            XOR checksum as single byte (0-255)
        """
        checksum = 0
        for byte in payload_bytes:
            checksum ^= byte
        return checksum & 0xFF

    @staticmethod
    def parse_frame(serial_port) -> Tuple[Optional[int], Optional[Dict[str, Any]]]:
        """
        Read and parse one frame from serial port

        Args:
            serial_port: Serial port object with read() method

        Returns:
            (msg_type, payload_dict) or (None, None) if invalid/incomplete
        """
        try:
            # Read SYNC byte
            sync = serial_port.read(1)
            if not sync or len(sync) == 0:
                return (None, None)

            if sync[0] != BinaryProtocolParser.SYNC_BYTE:
                logging.warning(f"Invalid SYNC byte: 0x{sync[0]:02X}, expected 0x{BinaryProtocolParser.SYNC_BYTE:02X}")
                return (None, None)

            # Read TYPE byte
            msg_type_byte = serial_port.read(1)
            if not msg_type_byte or len(msg_type_byte) == 0:
                logging.warning("Incomplete frame: missing TYPE byte")
                return (None, None)
            msg_type = msg_type_byte[0]

            # Read LENGTH (2 bytes, little-endian)
            length_bytes = serial_port.read(2)
            if len(length_bytes) != 2:
                logging.warning("Incomplete frame: missing LENGTH bytes")
                return (None, None)
            payload_length = struct.unpack('<H', length_bytes)[0]

            # Validate payload length
            if payload_length > 65535:
                logging.error(f"Invalid payload length: {payload_length}")
                return (None, None)

            # Read PAYLOAD
            payload = serial_port.read(payload_length)
            if len(payload) != payload_length:
                logging.warning(f"Incomplete frame: expected {payload_length} bytes, got {len(payload)}")
                return (None, None)

            # Read CHECKSUM
            checksum_byte = serial_port.read(1)
            if not checksum_byte or len(checksum_byte) == 0:
                logging.warning("Incomplete frame: missing CHECKSUM byte")
                return (None, None)

            # Verify checksum
            calculated = BinaryProtocolParser.calculate_checksum(payload)
            if calculated != checksum_byte[0]:
                logging.warning(
                    f"Checksum mismatch: expected 0x{checksum_byte[0]:02X}, "
                    f"calculated 0x{calculated:02X}"
                )
                return (None, None)

            # Parse payload based on message type
            payload_dict = BinaryProtocolParser._parse_payload(msg_type, payload)

            if payload_dict is None:
                logging.warning(f"Failed to parse payload for message type 0x{msg_type:02X}")
                return (None, None)

            return (msg_type, payload_dict)

        except Exception as e:
            logging.error(f"Exception during frame parsing: {e}")
            return (None, None)

    @staticmethod
    def _parse_payload(msg_type: int, payload: bytes) -> Optional[Dict[str, Any]]:
        """
        Parse payload bytes into dict based on message type

        Args:
            msg_type: Message type identifier
            payload: Raw payload bytes

        Returns:
            Parsed payload as dictionary, or None if parsing fails
        """
        try:
            if msg_type == BinaryProtocolParser.MSG_DEVICE_INVENTORY:
                return BinaryProtocolParser._parse_device_inventory(payload)
            elif msg_type == BinaryProtocolParser.MSG_SENSOR_INVENTORY:
                return BinaryProtocolParser._parse_sensor_inventory(payload)
            elif msg_type == BinaryProtocolParser.MSG_DATA:
                return BinaryProtocolParser._parse_data(payload)
            elif msg_type == BinaryProtocolParser.MSG_ERROR:
                return BinaryProtocolParser._parse_error(payload)
            elif msg_type == BinaryProtocolParser.MSG_HANDSHAKE_COMPLETE:
                return {'status': 'complete'}
            elif msg_type == BinaryProtocolParser.MSG_CMD_ACK:
                return BinaryProtocolParser._parse_cmd_ack(payload)
            else:
                logging.warning(f"Unknown message type: 0x{msg_type:02X}")
                return {'raw': payload.hex()}
        except Exception as e:
            logging.error(f"Payload parsing error for type 0x{msg_type:02X}: {e}")
            return None

    @staticmethod
    def _parse_device_inventory(payload: bytes) -> Dict[str, List[Dict[str, str]]]:
        """
        Parse DEVICE_INVENTORY payload

        Payload format:
        [device_count: 1 byte]
        For each device:
          [MAC: 6 bytes]
          [name_len: 1 byte]
          [name: UTF-8 string]
          [type_len: 1 byte]
          [type: UTF-8 string]

        Returns:
            {'devices': [{'mac': 'AA:BB:CC:DD:EE:FF', 'name': '...', 'type': '...'}, ...]}
        """
        devices = []
        offset = 0

        if len(payload) < 1:
            logging.error("DEVICE_INVENTORY payload too short")
            return {'devices': []}

        device_count = payload[offset]
        offset += 1

        for i in range(device_count):
            if offset + 6 > len(payload):
                logging.error(f"Incomplete MAC address for device {i}")
                break

            # Read MAC (6 bytes)
            mac_bytes = payload[offset:offset+6]
            mac = ':'.join(f'{b:02X}' for b in mac_bytes)
            offset += 6

            if offset >= len(payload):
                logging.error(f"Incomplete device {i}: missing name length")
                break

            # Read name
            name_len = payload[offset]
            offset += 1

            if offset + name_len > len(payload):
                logging.error(f"Incomplete device {i}: name truncated")
                break

            name = payload[offset:offset+name_len].decode('utf-8', errors='replace')
            offset += name_len

            if offset >= len(payload):
                logging.error(f"Incomplete device {i}: missing type length")
                break

            # Read type
            type_len = payload[offset]
            offset += 1

            if offset + type_len > len(payload):
                logging.error(f"Incomplete device {i}: type truncated")
                break

            device_type = payload[offset:offset+type_len].decode('utf-8', errors='replace')
            offset += type_len

            devices.append({'mac': mac, 'name': name, 'type': device_type})

        logging.info(f"Parsed {len(devices)} devices from inventory")
        return {'devices': devices}

    @staticmethod
    def _parse_sensor_inventory(payload: bytes) -> Dict[str, Any]:
        """
        Parse SENSOR_INVENTORY payload

        Payload format:
        [MAC: 6 bytes]
        [sensor_count: 1 byte]
        For each sensor:
          [type_len: 1 byte]
          [type: UTF-8 string]

        Returns:
            {'mac': '...', 'sensors': ['Temperature', 'Vibration', ...]}
        """
        if len(payload) < 7:
            logging.error("SENSOR_INVENTORY payload too short")
            return {'mac': 'UNKNOWN', 'sensors': []}

        offset = 0
        mac_bytes = payload[offset:offset+6]
        mac = ':'.join(f'{b:02X}' for b in mac_bytes)
        offset += 6

        sensor_count = payload[offset]
        offset += 1

        sensors = []
        for i in range(sensor_count):
            if offset >= len(payload):
                logging.error(f"Incomplete sensor {i}: missing type length")
                break

            type_len = payload[offset]
            offset += 1

            if offset + type_len > len(payload):
                logging.error(f"Incomplete sensor {i}: type truncated")
                break

            sensor_type = payload[offset:offset+type_len].decode('utf-8', errors='replace')
            offset += type_len
            sensors.append(sensor_type)

        logging.info(f"Parsed {len(sensors)} sensors for device {mac}")
        return {'mac': mac, 'sensors': sensors}

    @staticmethod
    def _parse_data(payload: bytes) -> Dict[str, Any]:
        """
        Parse DATA payload

        Payload format:
        [MAC: 6 bytes]
        [sensor_count: 1 byte]
        For each sensor:
          [type_len: 1 byte]
          [type: UTF-8 string]
          [value: 4 bytes float, little-endian]

        Returns:
            {'mac': '...', 'sensors': {'Temperature': 25.0, 'Vibration': 150.0, ...}}
        """
        if len(payload) < 7:
            logging.error("DATA payload too short")
            return {'mac': 'UNKNOWN', 'sensors': {}}

        offset = 0
        mac_bytes = payload[offset:offset+6]
        mac = ':'.join(f'{b:02X}' for b in mac_bytes)
        offset += 6

        sensor_count = payload[offset]
        offset += 1

        sensors = {}
        for i in range(sensor_count):
            if offset >= len(payload):
                logging.error(f"Incomplete sensor {i}: missing type length")
                break

            type_len = payload[offset]
            offset += 1

            if offset + type_len > len(payload):
                logging.error(f"Incomplete sensor {i}: type truncated")
                break

            sensor_type = payload[offset:offset+type_len].decode('utf-8', errors='replace')
            offset += type_len

            if offset + 4 > len(payload):
                logging.error(f"Incomplete sensor {i}: value truncated")
                break

            # Read float value (4 bytes, little-endian)
            value_bytes = payload[offset:offset+4]
            value = struct.unpack('<f', value_bytes)[0]
            offset += 4

            sensors[sensor_type] = value

        return {'mac': mac, 'sensors': sensors}

    @staticmethod
    def _parse_error(payload: bytes) -> Dict[str, Any]:
        """
        Parse ERROR payload

        Payload format:
        [MAC: 6 bytes]
        [error_code: 1 byte]
        [msg_len: 1 byte]
        [message: UTF-8 string]

        Returns:
            {'mac': '...', 'error_code': 1, 'message': '...'}
        """
        if len(payload) < 8:
            logging.error("ERROR payload too short")
            return {'mac': 'UNKNOWN', 'error_code': 0, 'message': 'Invalid error payload'}

        offset = 0
        mac_bytes = payload[offset:offset+6]
        mac = ':'.join(f'{b:02X}' for b in mac_bytes)
        offset += 6

        error_code = payload[offset]
        offset += 1

        msg_len = payload[offset]
        offset += 1

        if offset + msg_len > len(payload):
            message = payload[offset:].decode('utf-8', errors='replace')
        else:
            message = payload[offset:offset+msg_len].decode('utf-8', errors='replace')

        return {'mac': mac, 'error_code': error_code, 'message': message}

    @staticmethod
    def _parse_cmd_ack(payload: bytes) -> Dict[str, Any]:
        """
        Parse CMD_ACK payload

        Payload format:
        [MAC: 6 bytes]
        [status: 1 byte] (0=success, 1=failure)

        Returns:
            {'mac': '...', 'status': 'success'/'failure'}
        """
        if len(payload) < 7:
            logging.error("CMD_ACK payload too short")
            return {'mac': 'UNKNOWN', 'status': 'unknown'}

        mac_bytes = payload[0:6]
        mac = ':'.join(f'{b:02X}' for b in mac_bytes)

        status_byte = payload[6]
        status = 'success' if status_byte == 0 else 'failure'

        return {'mac': mac, 'status': status}

    @staticmethod
    def encode_command(mac_str: str, command_str: str) -> bytes:
        """
        Encode COMMAND message

        Args:
            mac_str: MAC address as "AA:BB:CC:DD:EE:FF" or "BROADCAST"
            command_str: Command string ("on", "off", "reset", etc.)

        Returns:
            Complete frame bytes to send to serial
        """
        # Convert MAC string to bytes
        if mac_str.upper() == "BROADCAST":
            mac_bytes = bytes([0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
        else:
            try:
                mac_parts = mac_str.split(':')
                if len(mac_parts) != 6:
                    raise ValueError("Invalid MAC format")
                mac_bytes = bytes([int(p, 16) for p in mac_parts])
            except (ValueError, IndexError) as e:
                logging.error(f"Invalid MAC address '{mac_str}': {e}")
                return bytes()

        # Encode command string
        cmd_bytes = command_str.encode('utf-8')
        cmd_len = len(cmd_bytes)

        if cmd_len > 255:
            logging.error(f"Command too long: {cmd_len} bytes")
            return bytes()

        # Build payload
        payload = mac_bytes + bytes([cmd_len]) + cmd_bytes

        # Calculate checksum
        checksum = BinaryProtocolParser.calculate_checksum(payload)

        # Build frame
        payload_length = len(payload)
        frame = bytes([BinaryProtocolParser.SYNC_BYTE,
                      BinaryProtocolParser.MSG_COMMAND]) + \
                struct.pack('<H', payload_length) + \
                payload + \
                bytes([checksum])

        logging.debug(f"Encoded COMMAND: MAC={mac_str}, CMD={command_str}, frame_size={len(frame)}")
        return frame

    @staticmethod
    def encode_ack_device(mac_str: str, device_id: int) -> bytes:
        """
        Encode ACK_DEVICE message

        Args:
            mac_str: MAC address as "AA:BB:CC:DD:EE:FF"
            device_id: Database device ID

        Returns:
            Complete frame bytes to send to serial
        """
        try:
            mac_parts = mac_str.split(':')
            if len(mac_parts) != 6:
                raise ValueError("Invalid MAC format")
            mac_bytes = bytes([int(p, 16) for p in mac_parts])
        except (ValueError, IndexError) as e:
            logging.error(f"Invalid MAC address '{mac_str}': {e}")
            return bytes()

        # Payload: MAC (6 bytes) + device_id (4 bytes, little-endian)
        payload = mac_bytes + struct.pack('<I', device_id)

        # Calculate checksum
        checksum = BinaryProtocolParser.calculate_checksum(payload)

        # Build frame
        payload_length = len(payload)
        frame = bytes([BinaryProtocolParser.SYNC_BYTE,
                      BinaryProtocolParser.MSG_ACK_DEVICE]) + \
                struct.pack('<H', payload_length) + \
                payload + \
                bytes([checksum])

        logging.debug(f"Encoded ACK_DEVICE: MAC={mac_str}, ID={device_id}")
        return frame

    @staticmethod
    def encode_start_streaming() -> bytes:
        """
        Encode START_STREAMING message (no payload)

        Returns:
            Complete frame bytes to send to serial
        """
        # Empty payload
        payload = bytes()

        # Calculate checksum (XOR of empty = 0)
        checksum = 0

        # Build frame
        frame = bytes([BinaryProtocolParser.SYNC_BYTE,
                      BinaryProtocolParser.MSG_START_STREAMING]) + \
                struct.pack('<H', 0) + \
                bytes([checksum])

        logging.info("Encoded START_STREAMING message")
        return frame


# Utility functions for debugging
def bytes_to_hex(data: bytes) -> str:
    """Convert bytes to hex string for debugging"""
    return ' '.join(f'{b:02X}' for b in data)


def mac_bytes_to_str(mac_bytes: bytes) -> str:
    """Convert 6-byte MAC to string format"""
    if len(mac_bytes) != 6:
        return "INVALID"
    return ':'.join(f'{b:02X}' for b in mac_bytes)
