<?php
/**
 * SensorReading Model
 * Handles sensor reading operations and data retrieval
 */

class SensorReading {
    private $db;
    
    public function __construct() {
        $this->db = Database::getInstance()->getConnection();
    }
    
    /**
     * Get sensor readings for a device within date range
     * @param int $deviceId
     * @param string $startDate
     * @param string $endDate
     * @param array $sensorTypes
     * @return array
     */
    public function getReadingsByDateRange($deviceId, $startDate, $endDate, $sensorTypes = ['Temperature', 'Vibration']) {
        try {
            $placeholders = implode(',', array_fill(0, count($sensorTypes), '?'));
            
            $sql = "SELECT 
                        m.timestamp,
                        sr.sensor_type,
                        sr.value
                    FROM SensorReading sr
                    INNER JOIN Measurement m ON sr.measurement_id = m.measurement_id
                    WHERE m.device_id = ?
                        AND m.timestamp BETWEEN ? AND ?
                        AND sr.sensor_type IN ($placeholders)
                    ORDER BY m.timestamp ASC, sr.sensor_type";
            
            $params = array_merge(
                [$deviceId, $startDate . ' 00:00:00', $endDate . ' 23:59:59'],
                $sensorTypes
            );
            
            $stmt = $this->db->prepare($sql);
            $stmt->execute($params);
            
            return $stmt->fetchAll();
        } catch (PDOException $e) {
            error_log("Error fetching sensor readings: " . $e->getMessage());
            return [];
        }
    }
    
    /**
     * Process readings for Chart.js format
     * @param array $readings
     * @return array|null
     */
    public function processForChart($readings) {
        if (empty($readings)) {
            return null;
        }
        
        // Organize data by timestamp
        $dataByTimestamp = [];
        
        foreach ($readings as $row) {
            $timestamp = $row['timestamp'];
            $sensorType = $row['sensor_type'];
            $value = (float)$row['value'];
            
            if (!isset($dataByTimestamp[$timestamp])) {
                $dataByTimestamp[$timestamp] = [];
            }
            
            $dataByTimestamp[$timestamp][$sensorType] = $value;
        }
        
        // Prepare arrays for Chart.js
        $labels = [];
        $datasets = [];
        
        // Get unique sensor types
        $sensorTypes = [];
        foreach ($readings as $row) {
            $sensorTypes[$row['sensor_type']] = true;
        }
        $sensorTypes = array_keys($sensorTypes);
        
        // Initialize dataset arrays
        foreach ($sensorTypes as $type) {
            $datasets[$type] = [];
        }
        
        // Fill data arrays
        foreach ($dataByTimestamp as $timestamp => $sensors) {
            $labels[] = date('Y-m-d H:i', strtotime($timestamp));
            
            foreach ($sensorTypes as $type) {
                $datasets[$type][] = $sensors[$type] ?? null;
            }
        }
        
        // Format for Chart.js
        $chartDatasets = [];
        $colorMap = [
            'Temperature' => ['border' => 'rgb(255, 99, 132)', 'bg' => 'rgba(255, 99, 132, 0.1)', 'axis' => 'y'],
            'Vibration' => ['border' => 'rgb(54, 162, 235)', 'bg' => 'rgba(54, 162, 235, 0.1)', 'axis' => 'y1'],
            'Pressure' => ['border' => 'rgb(75, 192, 192)', 'bg' => 'rgba(75, 192, 192, 0.1)', 'axis' => 'y'],
            'Humidity' => ['border' => 'rgb(255, 206, 86)', 'bg' => 'rgba(255, 206, 86, 0.1)', 'axis' => 'y1']
        ];
        
        foreach ($sensorTypes as $type) {
            $colors = $colorMap[$type] ?? ['border' => 'rgb(153, 102, 255)', 'bg' => 'rgba(153, 102, 255, 0.1)', 'axis' => 'y'];
            
            $chartDatasets[] = [
                'label' => $this->getSensorLabel($type),
                'data' => $datasets[$type],
                'borderColor' => $colors['border'],
                'backgroundColor' => $colors['bg'],
                'yAxisID' => $colors['axis'],
                'tension' => 0.1
            ];
        }
        
        return [
            'labels' => $labels,
            'datasets' => $chartDatasets
        ];
    }
    
    /**
     * Get formatted sensor label with unit
     * @param string $sensorType
     * @return string
     */
    private function getSensorLabel($sensorType) {
        $labels = [
            'Temperature' => 'Temperature (°C)',
            'Vibration' => 'Vibration (mm/s)',
            'Pressure' => 'Pressure (bar)',
            'Humidity' => 'Humidity (%)'
        ];
        
        return $labels[$sensorType] ?? $sensorType;
    }
    
    /**
     * Get latest reading for a sensor type
     * @param int $deviceId
     * @param string $sensorType
     * @return array|null
     */
    public function getLatestReading($deviceId, $sensorType) {
        try {
            $sql = "SELECT 
                        m.timestamp,
                        sr.sensor_type,
                        sr.value
                    FROM SensorReading sr
                    INNER JOIN Measurement m ON sr.measurement_id = m.measurement_id
                    WHERE m.device_id = :device_id
                        AND sr.sensor_type = :sensor_type
                    ORDER BY m.timestamp DESC
                    LIMIT 1";
            
            $stmt = $this->db->prepare($sql);
            $stmt->execute([
                ':device_id' => $deviceId,
                ':sensor_type' => $sensorType
            ]);
            
            return $stmt->fetch();
        } catch (PDOException $e) {
            error_log("Error fetching latest reading: " . $e->getMessage());
            return null;
        }
    }
    
    /**
     * Get aggregated statistics for sensor readings
     * @param int $deviceId
     * @param string $sensorType
     * @param string $startDate
     * @param string $endDate
     * @return array|null
     */
    public function getReadingStatistics($deviceId, $sensorType, $startDate, $endDate) {
        try {
            $sql = "SELECT 
                        sr.sensor_type,
                        COUNT(sr.reading_id) as reading_count,
                        AVG(sr.value) as avg_value,
                        MIN(sr.value) as min_value,
                        MAX(sr.value) as max_value,
                        STDDEV(sr.value) as std_deviation
                    FROM SensorReading sr
                    INNER JOIN Measurement m ON sr.measurement_id = m.measurement_id
                    WHERE m.device_id = :device_id
                        AND sr.sensor_type = :sensor_type
                        AND m.timestamp BETWEEN :start_date AND :end_date
                    GROUP BY sr.sensor_type";
            
            $stmt = $this->db->prepare($sql);
            $stmt->execute([
                ':device_id' => $deviceId,
                ':sensor_type' => $sensorType,
                ':start_date' => $startDate . ' 00:00:00',
                ':end_date' => $endDate . ' 23:59:59'
            ]);
            
            return $stmt->fetch();
        } catch (PDOException $e) {
            error_log("Error fetching reading statistics: " . $e->getMessage());
            return null;
        }
    }
    
    /**
     * Create a new sensor reading
     * @param int $measurementId
     * @param string $sensorType
     * @param float $value
     * @return int|false Reading ID or false on failure
     */
    public function createReading($measurementId, $sensorType, $value) {
        try {
            $sql = "INSERT INTO SensorReading (measurement_id, sensor_type, value) 
                    VALUES (:measurement_id, :sensor_type, :value)";
            
            $stmt = $this->db->prepare($sql);
            $stmt->execute([
                ':measurement_id' => $measurementId,
                ':sensor_type' => $sensorType,
                ':value' => $value
            ]);
            
            return $this->db->lastInsertId();
        } catch (PDOException $e) {
            error_log("Error creating sensor reading: " . $e->getMessage());
            return false;
        }
    }
}