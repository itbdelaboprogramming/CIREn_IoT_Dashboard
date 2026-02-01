<?php
/**
 * SensorReading Model
 * Handles sensor reading operations and data retrieval
 */

class SensorReading {
    // Stores the PDO database connection object
    private $db;

    /**
     * Constructor - Initializes database connection
     * Executes automatically when creating new SensorReading object
     */
    public function __construct() {
        // Create a new Database object and get its connection
        $database = new Database();
        $this->db = $database->getConnection();
    }
    
    /**
     * Get sensor readings for a device within date range
     * Retrieves all sensor readings between start and end dates for specified sensor types
     * Multi-device support: Pass null to get all sensor types dynamically
     *
     * @param int $deviceId The device_id to get readings for
     * @param string $startDate Start date in format 'YYYY-MM-DD'
     * @param string $endDate End date in format 'YYYY-MM-DD'
     * @param array|null $sensorTypes Array of sensor types to retrieve, or null for all types
     * @return array Array of sensor readings, empty array if error or no data
     */
    public function getReadingsByDateRange($deviceId, $startDate, $endDate, $sensorTypes = null) {
        try {
            // Multi-device support: If $sensorTypes is null, get all sensor types dynamically
            if ($sensorTypes === null || empty($sensorTypes)) {
                // Build query without sensor type filter to get ALL sensor types
                $sql = "SELECT
                            m.timestamp,
                            sr.sensor_type,
                            sr.value
                        FROM sensorreading sr
                        INNER JOIN measurement m ON sr.measurement_id = m.measurement_id
                        WHERE m.device_id = ?
                            AND m.timestamp BETWEEN ? AND ?
                        ORDER BY m.timestamp ASC, sr.sensor_type";

                // Build parameters array (no sensor types)
                $params = array();
                $params[] = $deviceId;
                $params[] = $startDate . ' 00:00:00';
                $params[] = $endDate . ' 23:59:59';

            } else {
                // Original behavior: Filter by specific sensor types
                // Step 1: Build placeholders for sensor types
                $placeholders = '';
                $sensorCount = count($sensorTypes);
                for ($i = 0; $i < $sensorCount; $i++) {
                    if ($i > 0) {
                        $placeholders .= ',';
                    }
                    $placeholders .= '?';
                }

                // Step 2: Build SQL query with sensor type filter
                $sql = "SELECT
                            m.timestamp,
                            sr.sensor_type,
                            sr.value
                        FROM sensorreading sr
                        INNER JOIN measurement m ON sr.measurement_id = m.measurement_id
                        WHERE m.device_id = ?
                            AND m.timestamp BETWEEN ? AND ?
                            AND sr.sensor_type IN ($placeholders)
                        ORDER BY m.timestamp ASC, sr.sensor_type";

                // Step 3: Build parameters array
                $params = array();
                $params[] = $deviceId;
                $params[] = $startDate . ' 00:00:00';
                $params[] = $endDate . ' 23:59:59';

                // Add all sensor types
                foreach ($sensorTypes as $type) {
                    $params[] = $type;
                }
            }

            // Step 4: Prepare and execute the query
            $stmt = $this->db->prepare($sql);
            $stmt->execute($params);

            // Step 5: Fetch all matching readings
            $readings = $stmt->fetchAll();

            // Step 6: Return the readings array
            return $readings;

        } catch (PDOException $e) {
            // If database error occurs, log it and return empty array
            error_log("Error fetching sensor readings: " . $e->getMessage());
            return array();
        }
    }
    
    /**
     * Process readings for Chart.js format
     * Transforms database readings into Chart.js compatible data structure
     *
     * @param array $readings Array of readings from database
     * @return array|null Chart data structure, or null if no readings
     */
    public function processForChart($readings) {
        // Step 1: Check if readings array is empty
        if (empty($readings)) {
            return null;
        }

        // ============================================
        // PART 1: Organize data by timestamp
        // ============================================
        // Build array structure: $dataByTimestamp['2024-12-15 10:00:00']['Temperature'] = 25.5
        $dataByTimestamp = array();

        foreach ($readings as $row) {
            // Extract values from current row
            $timestamp = $row['timestamp'];
            $sensorType = $row['sensor_type'];
            $value = (float)$row['value'];  // Convert to float number

            // Check if this timestamp already exists in array
            if (!isset($dataByTimestamp[$timestamp])) {
                // If not, create empty array for this timestamp
                $dataByTimestamp[$timestamp] = array();
            }

            // Store the sensor value for this timestamp and sensor type
            $dataByTimestamp[$timestamp][$sensorType] = $value;
        }

        // ============================================
        // PART 2: Get list of unique sensor types
        // ============================================
        // Instead of using array_keys trick, use explicit loop
        $sensorTypes = array();

        foreach ($readings as $row) {
            $sensorType = $row['sensor_type'];

            // Check if this sensor type already exists in list
            $alreadyExists = false;
            foreach ($sensorTypes as $existingType) {
                if ($existingType === $sensorType) {
                    $alreadyExists = true;
                    break;
                }
            }

            // If not exists, add it to the list
            if (!$alreadyExists) {
                $sensorTypes[] = $sensorType;
            }
        }

        // ============================================
        // PART 3: Initialize arrays for Chart.js
        // ============================================
        $labels = array();          // Will store timestamps for X-axis
        $datasets = array();        // Will store values for each sensor type

        // Create empty array for each sensor type
        foreach ($sensorTypes as $type) {
            $datasets[$type] = array();
        }

        // ============================================
        // PART 4: Fill arrays with data
        // ============================================
        foreach ($dataByTimestamp as $timestamp => $sensors) {
            // Add formatted timestamp to labels array (for X-axis)
            $formattedTime = date('Y-m-d H:i', strtotime($timestamp));
            $labels[] = $formattedTime;

            // For each sensor type, add value to its dataset
            foreach ($sensorTypes as $type) {
                // Check if this sensor type has value for this timestamp
                if (isset($sensors[$type])) {
                    $value = $sensors[$type];
                } else {
                    $value = null;  // No data for this timestamp
                }
                $datasets[$type][] = $value;
            }
        }

        // ============================================
        // PART 5: Apply colors and formatting for Chart.js
        // ============================================
        // Define color scheme for each sensor type
        // Multi-device support: Additional sensor types with distinct colors
        $colorMap = array(
            'Temperature' => array('border' => 'rgb(255, 99, 132)', 'bg' => 'rgba(255, 99, 132, 0.1)', 'axis' => 'y'),
            'Vibration' => array('border' => 'rgb(54, 162, 235)', 'bg' => 'rgba(54, 162, 235, 0.1)', 'axis' => 'y1'),
            'Pressure' => array('border' => 'rgb(75, 192, 192)', 'bg' => 'rgba(75, 192, 192, 0.1)', 'axis' => 'y'),
            'Humidity' => array('border' => 'rgb(255, 206, 86)', 'bg' => 'rgba(255, 206, 86, 0.1)', 'axis' => 'y1'),
            'RPM' => array('border' => 'rgb(153, 102, 255)', 'bg' => 'rgba(153, 102, 255, 0.1)', 'axis' => 'y'),
            'Current' => array('border' => 'rgb(255, 159, 64)', 'bg' => 'rgba(255, 159, 64, 0.1)', 'axis' => 'y1'),
            'Voltage' => array('border' => 'rgb(201, 203, 207)', 'bg' => 'rgba(201, 203, 207, 0.1)', 'axis' => 'y'),
            'Power' => array('border' => 'rgb(83, 102, 255)', 'bg' => 'rgba(83, 102, 255, 0.1)', 'axis' => 'y1')
        );

        // Build final datasets array for Chart.js
        $chartDatasets = array();
        $colorIndex = 0;
        $defaultColors = array(
            'rgb(255, 99, 132)', 'rgb(54, 162, 235)', 'rgb(75, 192, 192)',
            'rgb(255, 206, 86)', 'rgb(153, 102, 255)', 'rgb(255, 159, 64)',
            'rgb(201, 203, 207)', 'rgb(83, 102, 255)'
        );

        foreach ($sensorTypes as $type) {
            // Get colors for this sensor type
            if (isset($colorMap[$type])) {
                $colors = $colorMap[$type];
            } else {
                // Multi-device support: Generate color for unknown sensor types
                // Use hash-based color selection for consistency
                $hash = crc32($type);
                $colorIdx = abs($hash) % count($defaultColors);
                $borderColor = $defaultColors[$colorIdx];

                // Create transparent background from border color
                $bgColor = str_replace('rgb', 'rgba', $borderColor);
                $bgColor = str_replace(')', ', 0.1)', $bgColor);

                $colors = array(
                    'border' => $borderColor,
                    'bg' => $bgColor,
                    'axis' => ($colorIndex % 2 === 0) ? 'y' : 'y1'
                );
                $colorIndex++;
            }

            // Create dataset object for this sensor type
            $dataset = array(
                'label' => $this->getSensorLabel($type),
                'data' => $datasets[$type],
                'borderColor' => $colors['border'],
                'backgroundColor' => $colors['bg'],
                'yAxisID' => $colors['axis'],
                'tension' => 0.1
            );

            // Add to final datasets array
            $chartDatasets[] = $dataset;
        }

        // ============================================
        // PART 6: Return final Chart.js structure
        // ============================================
        $chartData = array(
            'labels' => $labels,
            'datasets' => $chartDatasets
        );

        return $chartData;
    }
    
    /**
     * Get formatted sensor label with unit
     * Adds measurement unit to sensor type name for chart labels
     *
     * @param string $sensorType The sensor type (e.g., 'Temperature')
     * @return string Formatted label with unit (e.g., 'Temperature (°C)')
     */
    private function getSensorLabel($sensorType) {
        // Define labels with units for each sensor type
        $labels = array(
            'Temperature' => 'Temperature (°C)',
            'Vibration' => 'Vibration (mm/s)',
            'Pressure' => 'Pressure (bar)',
            'Humidity' => 'Humidity (%)'
        );

        // Check if label exists for this sensor type
        if (isset($labels[$sensorType])) {
            return $labels[$sensorType];
        } else {
            // If no label defined, return sensor type as-is
            return $sensorType;
        }
    }
    
    /**
     * Get latest reading for a sensor type
     * Retrieves the most recent sensor reading for specified device and sensor type
     *
     * @param int $deviceId The device_id to get reading for
     * @param string $sensorType The sensor type (e.g., 'Temperature')
     * @return array|null Latest reading data, or null if not found/error
     */
    public function getLatestReading($deviceId, $sensorType) {
        try {
            // Step 1: Write SQL query to get latest reading
            // ORDER BY timestamp DESC sorts newest first
            // LIMIT 1 returns only the first (newest) row
            $sql = "SELECT
                        m.timestamp,
                        sr.sensor_type,
                        sr.value
                    FROM sensorreading sr
                    INNER JOIN measurement m ON sr.measurement_id = m.measurement_id
                    WHERE m.device_id = :device_id
                        AND sr.sensor_type = :sensor_type
                    ORDER BY m.timestamp DESC
                    LIMIT 1";

            // Step 2: Prepare the statement
            $stmt = $this->db->prepare($sql);

            // Step 3: Execute with parameters
            $parameters = array(
                ':device_id' => $deviceId,
                ':sensor_type' => $sensorType
            );
            $stmt->execute($parameters);

            // Step 4: Fetch the latest reading
            $reading = $stmt->fetch();

            // Step 5: Return the reading
            return $reading;

        } catch (PDOException $e) {
            // If database error occurs, log it and return null
            error_log("Error fetching latest reading: " . $e->getMessage());
            return null;
        }
    }
    
    /**
     * Get aggregated statistics for sensor readings
     * Calculates average, min, max, count, and standard deviation for a date range
     *
     * @param int $deviceId The device_id to get statistics for
     * @param string $sensorType The sensor type (e.g., 'Temperature')
     * @param string $startDate Start date in format 'YYYY-MM-DD'
     * @param string $endDate End date in format 'YYYY-MM-DD'
     * @return array|null Statistics data, or null if error
     */
    public function getReadingStatistics($deviceId, $sensorType, $startDate, $endDate) {
        try {
            // Step 1: Write SQL query with aggregation functions
            // COUNT counts total readings
            // AVG calculates average value
            // MIN finds minimum value
            // MAX finds maximum value
            // STDDEV calculates standard deviation
            $sql = "SELECT
                        sr.sensor_type,
                        COUNT(sr.reading_id) as reading_count,
                        AVG(sr.value) as avg_value,
                        MIN(sr.value) as min_value,
                        MAX(sr.value) as max_value,
                        STDDEV(sr.value) as std_deviation
                    FROM sensorreading sr
                    INNER JOIN measurement m ON sr.measurement_id = m.measurement_id
                    WHERE m.device_id = :device_id
                        AND sr.sensor_type = :sensor_type
                        AND m.timestamp BETWEEN :start_date AND :end_date
                    GROUP BY sr.sensor_type";

            // Step 2: Prepare the statement
            $stmt = $this->db->prepare($sql);

            // Step 3: Build parameters with full datetime
            $parameters = array(
                ':device_id' => $deviceId,
                ':sensor_type' => $sensorType,
                ':start_date' => $startDate . ' 00:00:00',
                ':end_date' => $endDate . ' 23:59:59'
            );

            // Step 4: Execute the query
            $stmt->execute($parameters);

            // Step 5: Fetch the statistics
            $stats = $stmt->fetch();

            // Step 6: Return the statistics
            return $stats;

        } catch (PDOException $e) {
            // If database error occurs, log it and return null
            error_log("Error fetching reading statistics: " . $e->getMessage());
            return null;
        }
    }
    
    /**
     * Create a new sensor reading
     * Inserts a new sensor reading record into database
     *
     * @param int $measurementId The measurement_id this reading belongs to
     * @param string $sensorType The sensor type (e.g., 'Temperature')
     * @param float $value The sensor value
     * @return int|false Returns new reading_id if successful, false if failed
     */
    public function createReading($measurementId, $sensorType, $value) {
        try {
            // Step 1: Write INSERT SQL with placeholders
            $sql = "INSERT INTO sensorreading (measurement_id, sensor_type, value)
                    VALUES (:measurement_id, :sensor_type, :value)";

            // Step 2: Prepare the statement
            $stmt = $this->db->prepare($sql);

            // Step 3: Build parameters array
            $parameters = array(
                ':measurement_id' => $measurementId,
                ':sensor_type' => $sensorType,
                ':value' => $value
            );

            // Step 4: Execute the INSERT
            $stmt->execute($parameters);

            // Step 5: Get the auto-generated reading_id
            $newReadingId = $this->db->lastInsertId();

            // Step 6: Return the new reading ID
            return $newReadingId;

        } catch (PDOException $e) {
            // If database error occurs, log it and return false
            error_log("Error creating sensor reading: " . $e->getMessage());
            return false;
        }
    }

    /**
     * Get available sensor types for a device
     * Multi-device support: Discover all sensor types recorded for a device
     *
     * @param int $deviceId The device_id to get sensor types for
     * @return array Array of sensor type names, empty array if error
     */
    public function getAvailableSensorTypes($deviceId) {
        try {
            // Step 1: Write SQL query to get distinct sensor types
            $sql = "SELECT DISTINCT sr.sensor_type
                    FROM sensorreading sr
                    INNER JOIN measurement m ON sr.measurement_id = m.measurement_id
                    WHERE m.device_id = :device_id
                    ORDER BY sr.sensor_type ASC";

            // Step 2: Prepare the statement
            $stmt = $this->db->prepare($sql);

            // Step 3: Execute with device_id parameter
            $parameters = array(':device_id' => $deviceId);
            $stmt->execute($parameters);

            // Step 4: Fetch all sensor types
            $rows = $stmt->fetchAll();

            // Step 5: Extract sensor type names into simple array
            $sensorTypes = array();
            foreach ($rows as $row) {
                $sensorTypes[] = $row['sensor_type'];
            }

            // Step 6: Return the array
            return $sensorTypes;

        } catch (PDOException $e) {
            // If database error occurs, log it and return empty array
            error_log("Error fetching available sensor types: " . $e->getMessage());
            return array();
        }
    }
}