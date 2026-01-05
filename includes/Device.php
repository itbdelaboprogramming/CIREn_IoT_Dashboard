<?php
/**
 * Device Model
 * Handles all device-related database operations
 */

class Device {
    // Stores the PDO database connection object
    private $db;

    /**
     * Constructor - Initializes database connection
     * Executes automatically when creating new Device object
     */
    public function __construct() {
        // Create a new Database object and get its connection
        $database = new Database();
        $this->db = $database->getConnection();
    }
    
    /**
     * Get all devices from database
     * Returns an array of all devices, sorted alphabetically by name
     *
     * @return array Array of devices, each device is an associative array
     *               Returns empty array if error occurs
     */
    public function getAllDevices() {
        // Use try-catch to handle database errors
        try {
            // Step 1: Write SQL query to select all devices
            // ORDER BY sorts results alphabetically by device_name
            $sql = "SELECT device_id, device_name, device_type
                    FROM Device
                    ORDER BY device_name ASC";

            // Step 2: Execute the query
            // query() is used for SELECT statements without parameters
            $stmt = $this->db->query($sql);

            // Step 3: Fetch all results as an array
            // Each device will be an associative array (key-value pairs)
            $devices = $stmt->fetchAll();

            // Step 4: Return the array of devices
            return $devices;

        } catch (PDOException $e) {
            // If database error occurs, log it and return empty array
            error_log("Error fetching devices: " . $e->getMessage());
            return array();
        }
    }
    
    /**
     * Get a single device by its ID
     * Searches for device with matching device_id
     *
     * @param int $deviceId The device_id to search for
     * @return array|null Associative array with device data, or null if not found/error
     */
    public function getDeviceById($deviceId) {
        try {
            // Step 1: Write SQL query with placeholder
            // :device_id is a named placeholder (prevents SQL injection)
            $sql = "SELECT device_id, device_name, device_type
                    FROM Device
                    WHERE device_id = :device_id";

            // Step 2: Prepare the SQL statement
            // prepare() creates a prepared statement (safer than direct queries)
            $stmt = $this->db->prepare($sql);

            // Step 3: Execute the statement with actual value
            // Array maps placeholder name to actual value
            $parameters = array(':device_id' => $deviceId);
            $stmt->execute($parameters);

            // Step 4: Fetch single row result
            // fetch() returns one row (not fetchAll())
            // Returns false if no matching device found
            $device = $stmt->fetch();

            // Step 5: Return the device data
            return $device;

        } catch (PDOException $e) {
            // If database error occurs, log it and return null
            error_log("Error fetching device: " . $e->getMessage());
            return null;
        }
    }
    
    /**
     * Create new device in database
     * Inserts a new device record with name and type
     *
     * @param string $name Device name (e.g., "Main Pump")
     * @param string $type Device type (e.g., "Type A")
     * @return int|false Returns new device_id if successful, false if failed
     */
    public function createDevice($name, $type) {
        try {
            // Step 1: Write INSERT SQL with placeholders
            $sql = "INSERT INTO Device (device_name, device_type)
                    VALUES (:name, :type)";

            // Step 2: Prepare the statement
            $stmt = $this->db->prepare($sql);

            // Step 3: Create parameters array
            // Maps each placeholder to its actual value
            $parameters = array(
                ':name' => $name,
                ':type' => $type
            );

            // Step 4: Execute the INSERT statement
            $stmt->execute($parameters);

            // Step 5: Get the auto-generated device_id
            // lastInsertId() returns the ID of the newly inserted row
            $newDeviceId = $this->db->lastInsertId();

            // Step 6: Return the new device ID
            return $newDeviceId;

        } catch (PDOException $e) {
            // If database error occurs, log it and return false
            error_log("Error creating device: " . $e->getMessage());
            return false;
        }
    }
    
    /**
     * Update existing device information
     * Modifies device_name and device_type for specified device_id
     *
     * @param int $deviceId The device_id to update
     * @param string $name New device name
     * @param string $type New device type
     * @return bool True if update successful, false if failed
     */
    public function updateDevice($deviceId, $name, $type) {
        try {
            // Step 1: Write UPDATE SQL with placeholders
            $sql = "UPDATE Device
                    SET device_name = :name, device_type = :type
                    WHERE device_id = :device_id";

            // Step 2: Prepare the statement
            $stmt = $this->db->prepare($sql);

            // Step 3: Create parameters array
            $parameters = array(
                ':device_id' => $deviceId,
                ':name' => $name,
                ':type' => $type
            );

            // Step 4: Execute the UPDATE statement
            // execute() returns true if successful, false if failed
            $success = $stmt->execute($parameters);

            // Step 5: Return the result
            return $success;

        } catch (PDOException $e) {
            // If database error occurs, log it and return false
            error_log("Error updating device: " . $e->getMessage());
            return false;
        }
    }

    /**
     * Delete device from database
     * Removes device record matching specified device_id
     *
     * @param int $deviceId The device_id to delete
     * @return bool True if deletion successful, false if failed
     */
    public function deleteDevice($deviceId) {
        try {
            // Step 1: Write DELETE SQL with placeholder
            $sql = "DELETE FROM Device WHERE device_id = :device_id";

            // Step 2: Prepare the statement
            $stmt = $this->db->prepare($sql);

            // Step 3: Create parameters array
            $parameters = array(':device_id' => $deviceId);

            // Step 4: Execute the DELETE statement
            $success = $stmt->execute($parameters);

            // Step 5: Return the result
            return $success;

        } catch (PDOException $e) {
            // If database error occurs, log it and return false
            error_log("Error deleting device: " . $e->getMessage());
            return false;
        }
    }
    
    /**
     * Get statistical information about a device
     * Returns total measurements, total readings, and date range of data
     *
     * @param int $deviceId The device_id to get statistics for
     * @return array|null Associative array with statistics, or null if error
     */
    public function getDeviceStats($deviceId) {
        try {
            // Step 1: Write complex SQL query with JOINs and aggregations
            // This query combines data from Device, Measurement, and SensorReading tables
            // LEFT JOIN ensures device info is returned even if no measurements exist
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

            // Step 2: Prepare the statement
            $stmt = $this->db->prepare($sql);

            // Step 3: Execute with device_id parameter
            $parameters = array(':device_id' => $deviceId);
            $stmt->execute($parameters);

            // Step 4: Fetch the statistics row
            $stats = $stmt->fetch();

            // Step 5: Return statistics array
            return $stats;

        } catch (PDOException $e) {
            // If database error occurs, log it and return null
            error_log("Error fetching device stats: " . $e->getMessage());
            return null;
        }
    }
}