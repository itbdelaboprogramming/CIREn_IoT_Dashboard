<?php
/**
 * Device Model
 * Handles all device-related database operations
 */

class Device {
    private $db;
    
    public function __construct() {
        $this->db = Database::getInstance()->getConnection();
    }
    
    /**
     * Get all devices
     * @return array
     */
    public function getAllDevices() {
        try {
            $sql = "SELECT device_id, device_name, device_type 
                    FROM Device 
                    ORDER BY device_name ASC";
            
            $stmt = $this->db->query($sql);
            return $stmt->fetchAll();
        } catch (PDOException $e) {
            error_log("Error fetching devices: " . $e->getMessage());
            return [];
        }
    }
    
    /**
     * Get device by ID
     * @param int $deviceId
     * @return array|null
     */
    public function getDeviceById($deviceId) {
        try {
            $sql = "SELECT device_id, device_name, device_type 
                    FROM Device 
                    WHERE device_id = :device_id";
            
            $stmt = $this->db->prepare($sql);
            $stmt->execute([':device_id' => $deviceId]);
            
            return $stmt->fetch();
        } catch (PDOException $e) {
            error_log("Error fetching device: " . $e->getMessage());
            return null;
        }
    }
    
    /**
     * Create new device
     * @param string $name
     * @param string $type
     * @return int|false Device ID or false on failure
     */
    public function createDevice($name, $type) {
        try {
            $sql = "INSERT INTO Device (device_name, device_type) 
                    VALUES (:name, :type)";
            
            $stmt = $this->db->prepare($sql);
            $stmt->execute([
                ':name' => $name,
                ':type' => $type
            ]);
            
            return $this->db->lastInsertId();
        } catch (PDOException $e) {
            error_log("Error creating device: " . $e->getMessage());
            return false;
        }
    }
    
    /**
     * Update device
     * @param int $deviceId
     * @param string $name
     * @param string $type
     * @return bool
     */
    public function updateDevice($deviceId, $name, $type) {
        try {
            $sql = "UPDATE Device 
                    SET device_name = :name, device_type = :type 
                    WHERE device_id = :device_id";
            
            $stmt = $this->db->prepare($sql);
            return $stmt->execute([
                ':device_id' => $deviceId,
                ':name' => $name,
                ':type' => $type
            ]);
        } catch (PDOException $e) {
            error_log("Error updating device: " . $e->getMessage());
            return false;
        }
    }
    
    /**
     * Delete device
     * @param int $deviceId
     * @return bool
     */
    public function deleteDevice($deviceId) {
        try {
            $sql = "DELETE FROM Device WHERE device_id = :device_id";
            $stmt = $this->db->prepare($sql);
            return $stmt->execute([':device_id' => $deviceId]);
        } catch (PDOException $e) {
            error_log("Error deleting device: " . $e->getMessage());
            return false;
        }
    }
    
    /**
     * Get device statistics
     * @param int $deviceId
     * @return array|null
     */
    public function getDeviceStats($deviceId) {
        try {
            $sql = "SELECT 
                        COUNT(DISTINCT m.measurement_id) as total_measurements,
                        MIN(m.timestamp) as first_reading,
                        MAX(m.timestamp) as last_reading,
                        COUNT(DISTINCT sr.reading_id) as total_readings
                    FROM Device d
                    LEFT JOIN Measurement m ON d.device_id = m.device_id
                    LEFT JOIN SensorReading sr ON m.measurement_id = sr.measurement_id
                    WHERE d.device_id = :device_id
                    GROUP BY d.device_id";
            
            $stmt = $this->db->prepare($sql);
            $stmt->execute([':device_id' => $deviceId]);
            
            return $stmt->fetch();
        } catch (PDOException $e) {
            error_log("Error fetching device stats: " . $e->getMessage());
            return null;
        }
    }
}