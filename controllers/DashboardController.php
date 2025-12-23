<?php
/**
 * Dashboard Controller
 * Handles dashboard logic and view rendering
 */

class DashboardController {
    private $deviceModel;
    private $sensorReadingModel;
    
    public function __construct() {
        $this->deviceModel = new Device();
        $this->sensorReadingModel = new SensorReading();
    }
    
    /**
     * Display dashboard page
     */
    public function index() {
        $data = [
            'devices' => $this->deviceModel->getAllDevices(),
            'chartData' => null,
            'errorMessage' => null,
            'deviceName' => '',
            'selectedDevice' => null,
            'startDate' => '2024-12-11',
            'endDate' => '2024-12-21'
        ];
        
        // Handle form submission
        if ($_SERVER['REQUEST_METHOD'] === 'POST' && isset($_POST['filter'])) {
            $result = $this->handleFilterRequest();
            $data = array_merge($data, $result);
        }
        
        $this->render('dashboard', $data);
    }
    
    /**
     * Handle filter form submission
     * @return array
     */
    private function handleFilterRequest() {
        $deviceId = filter_input(INPUT_POST, 'device_id', FILTER_VALIDATE_INT);
        $startDate = htmlspecialchars($_POST['start_date'] ?? '', ENT_QUOTES, 'UTF-8');
        $endDate = htmlspecialchars($_POST['end_date'] ?? '', ENT_QUOTES, 'UTF-8');
        
        $result = [
            'selectedDevice' => $deviceId,
            'startDate' => $startDate,
            'endDate' => $endDate,
            'chartData' => null,
            'errorMessage' => null,
            'deviceName' => ''
        ];
        
        // Validate inputs
        if (!$deviceId || !$startDate || !$endDate) {
            $result['errorMessage'] = "Please select a device and provide valid date range.";
            return $result;
        }
        
        // Validate date range
        if (strtotime($startDate) > strtotime($endDate)) {
            $result['errorMessage'] = "Start date must be before end date.";
            return $result;
        }
        
        // Get device info
        $device = $this->deviceModel->getDeviceById($deviceId);
        if (!$device) {
            $result['errorMessage'] = "Device not found.";
            return $result;
        }
        
        $result['deviceName'] = $device['device_name'];
        
        // Get sensor readings
        $readings = $this->sensorReadingModel->getReadingsByDateRange(
            $deviceId,
            $startDate,
            $endDate,
            ['Temperature', 'Vibration']
        );
        
        if (empty($readings)) {
            $result['errorMessage'] = "No data found for the selected device and date range.";
            return $result;
        }
        
        // Process data for chart
        $result['chartData'] = $this->sensorReadingModel->processForChart($readings);
        
        return $result;
    }
    
    /**
     * Render view
     * @param string $view
     * @param array $data
     */
    private function render($view, $data = []) {
        extract($data);
        $chartDataJson = $chartData ? json_encode($chartData) : 'null';
        
        require_once __DIR__ . '/../views/' . $view . '.php';
    }
    
    /**
     * Get device statistics (AJAX endpoint)
     */
    public function getDeviceStats() {
        header('Content-Type: application/json');
        
        $deviceId = filter_input(INPUT_GET, 'device_id', FILTER_VALIDATE_INT);
        
        if (!$deviceId) {
            echo json_encode(['error' => 'Invalid device ID']);
            return;
        }
        
        $stats = $this->deviceModel->getDeviceStats($deviceId);
        echo json_encode($stats ?: ['error' => 'No statistics available']);
    }
    
    /**
     * Get sensor data (AJAX endpoint)
     */
    public function getSensorData() {
        header('Content-Type: application/json');
        
        $deviceId = filter_input(INPUT_GET, 'device_id', FILTER_VALIDATE_INT);
        $startDate = htmlspecialchars($_GET['start_date'] ?? '', ENT_QUOTES, 'UTF-8');
        $endDate = htmlspecialchars($_GET['end_date'] ?? '', ENT_QUOTES, 'UTF-8');
        
        if (!$deviceId || !$startDate || !$endDate) {
            echo json_encode(['error' => 'Invalid parameters']);
            return;
        }
        
        $readings = $this->sensorReadingModel->getReadingsByDateRange(
            $deviceId,
            $startDate,
            $endDate,
            ['Temperature', 'Vibration']
        );
        
        if (empty($readings)) {
            echo json_encode(['error' => 'No data found']);
            return;
        }
        
        $chartData = $this->sensorReadingModel->processForChart($readings);
        echo json_encode($chartData);
    }
}