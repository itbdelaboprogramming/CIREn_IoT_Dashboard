<?php
/**
 * Dashboard Controller
 * Handles dashboard logic and view rendering
 */

class DashboardController {
    // Stores Device model object for database operations on devices
    private $deviceModel;

    // Stores SensorReading model object for database operations on sensor readings
    private $sensorReadingModel;

    /**
     * Constructor - Initializes model objects
     * Executes automatically when creating new DashboardController object
     */
    public function __construct() {
        // Create Device model object
        $this->deviceModel = new Device();

        // Create SensorReading model object
        $this->sensorReadingModel = new SensorReading();
    }
    
    /**
     * Display dashboard page
     * Main entry point for the dashboard - loads initial data and handles form submissions
     */
    public function index() {
        // Step 1: Set up default data for the page
        // Instead of using short array syntax [], use array()
        $data = array(
            'devices' => $this->deviceModel->getAllDevices(),
            'chartData' => null,
            'errorMessage' => null,
            'deviceName' => '',
            'selectedDevice' => null,
            'startDate' => '2024-12-11',
            'endDate' => '2024-12-21'
        );

        // Step 2: Check if user submitted the filter form
        // $_SERVER['REQUEST_METHOD'] tells us if it's a GET or POST request
        $isPostRequest = ($_SERVER['REQUEST_METHOD'] === 'POST');
        $filterButtonClicked = isset($_POST['filter']);

        if ($isPostRequest && $filterButtonClicked) {
            // User submitted the filter form, process it
            $result = $this->handleFilterRequest();

            // Merge the filter results with default data
            // Instead of array_merge, use explicit loop
            foreach ($result as $key => $value) {
                $data[$key] = $value;
            }
        }

        // Step 3: Display the dashboard page
        $this->render('dashboard', $data);
    }
    
    /**
     * Handle filter form submission
     * Processes user input from filter form and retrieves sensor data
     *
     * @return array Array containing filter results and any error messages
     */
    private function handleFilterRequest() {
        // ============================================
        // PART 1: Get and validate form inputs
        // ============================================

        // Get device_id from POST data
        // Instead of filter_input, use basic approach with manual validation
        if (isset($_POST['device_id']) && is_numeric($_POST['device_id'])) {
            $deviceId = (int)$_POST['device_id'];
        } else {
            $deviceId = null;
        }

        // Get start_date from POST data
        // Instead of ?? operator, use isset() check
        if (isset($_POST['start_date'])) {
            $startDate = htmlspecialchars($_POST['start_date'], ENT_QUOTES, 'UTF-8');
        } else {
            $startDate = '';
        }

        // Get end_date from POST data
        if (isset($_POST['end_date'])) {
            $endDate = htmlspecialchars($_POST['end_date'], ENT_QUOTES, 'UTF-8');
        } else {
            $endDate = '';
        }

        // Prepare result array with default values
        $result = array(
            'selectedDevice' => $deviceId,
            'startDate' => $startDate,
            'endDate' => $endDate,
            'chartData' => null,
            'errorMessage' => null,
            'deviceName' => ''
        );

        // ============================================
        // PART 2: Validate that all required fields are filled
        // ============================================
        if (!$deviceId || !$startDate || !$endDate) {
            $result['errorMessage'] = "Please select a device and provide valid date range.";
            return $result;
        }

        // ============================================
        // PART 3: Validate that start date is before end date
        // ============================================
        $startTimestamp = strtotime($startDate);
        $endTimestamp = strtotime($endDate);

        if ($startTimestamp > $endTimestamp) {
            $result['errorMessage'] = "Start date must be before end date.";
            return $result;
        }

        // ============================================
        // PART 4: Check if device exists in database
        // ============================================
        $device = $this->deviceModel->getDeviceById($deviceId);

        if (!$device) {
            $result['errorMessage'] = "Device not found.";
            return $result;
        }

        // Store device name for display
        $result['deviceName'] = $device['device_name'];

        // ============================================
        // PART 5: Get sensor readings from database
        // ============================================
        $sensorTypes = array('Temperature', 'Vibration');
        $readings = $this->sensorReadingModel->getReadingsByDateRange(
            $deviceId,
            $startDate,
            $endDate,
            $sensorTypes
        );

        // Check if any readings were found
        if (empty($readings)) {
            $result['errorMessage'] = "No data found for the selected device and date range.";
            return $result;
        }

        // ============================================
        // PART 6: Process readings into Chart.js format
        // ============================================
        $result['chartData'] = $this->sensorReadingModel->processForChart($readings);

        // Return result array with all data
        return $result;
    }
    
    /**
     * Render view
     * Loads and displays a view file, passing data to it
     *
     * @param string $view Name of view file (without .php extension)
     * @param array $data Data to pass to the view
     */
    private function render($view, $data = array()) {
        // Step 1: Extract array keys into individual variables
        // extract() converts array keys to variable names
        // Example: array('devices' => [...]) becomes $devices = [...]
        // This allows the view file to use $devices directly
        extract($data);

        // Step 2: Convert chart data to JSON format
        // Check if chartData exists and is not null
        if ($chartData) {
            // Convert PHP array to JSON string for JavaScript
            $chartDataJson = json_encode($chartData);
        } else {
            // If no chart data, use literal 'null' for JavaScript
            $chartDataJson = 'null';
        }

        // Step 3: Load the view file
        // __DIR__ is the directory of current file
        // Build path to view file and include it
        $viewPath = __DIR__ . '/../views/' . $view . '.php';
        require_once $viewPath;
    }
    
    /**
     * Get device statistics (AJAX endpoint)
     * Returns device statistics as JSON
     * Called via AJAX from JavaScript
     */
    public function getDeviceStats() {
        // Step 1: Set response header to tell browser this is JSON data
        header('Content-Type: application/json');

        // Step 2: Get device_id from URL parameter
        // Instead of filter_input, use basic validation
        if (isset($_GET['device_id']) && is_numeric($_GET['device_id'])) {
            $deviceId = (int)$_GET['device_id'];
        } else {
            $deviceId = null;
        }

        // Step 3: Validate device_id
        if (!$deviceId) {
            $error = array('error' => 'Invalid device ID');
            echo json_encode($error);
            return;
        }

        // Step 4: Get statistics from database
        $stats = $this->deviceModel->getDeviceStats($deviceId);

        // Step 5: Return statistics as JSON
        if ($stats) {
            echo json_encode($stats);
        } else {
            $error = array('error' => 'No statistics available');
            echo json_encode($error);
        }
    }
    
    /**
     * Get sensor data (AJAX endpoint)
     * Returns sensor readings as JSON for chart display
     * Called via AJAX from JavaScript
     */
    public function getSensorData() {
        // Step 1: Set response header to tell browser this is JSON data
        header('Content-Type: application/json');

        // Step 2: Get parameters from URL
        // Validate device_id
        if (isset($_GET['device_id']) && is_numeric($_GET['device_id'])) {
            $deviceId = (int)$_GET['device_id'];
        } else {
            $deviceId = null;
        }

        // Get start_date
        if (isset($_GET['start_date'])) {
            $startDate = htmlspecialchars($_GET['start_date'], ENT_QUOTES, 'UTF-8');
        } else {
            $startDate = '';
        }

        // Get end_date
        if (isset($_GET['end_date'])) {
            $endDate = htmlspecialchars($_GET['end_date'], ENT_QUOTES, 'UTF-8');
        } else {
            $endDate = '';
        }

        // Step 3: Validate all parameters are present
        if (!$deviceId || !$startDate || !$endDate) {
            $error = array('error' => 'Invalid parameters');
            echo json_encode($error);
            return;
        }

        // Step 4: Get sensor readings from database
        $sensorTypes = array('Temperature', 'Vibration');
        $readings = $this->sensorReadingModel->getReadingsByDateRange(
            $deviceId,
            $startDate,
            $endDate,
            $sensorTypes
        );

        // Step 5: Check if readings were found
        if (empty($readings)) {
            $error = array('error' => 'No data found');
            echo json_encode($error);
            return;
        }

        // Step 6: Process readings into Chart.js format
        $chartData = $this->sensorReadingModel->processForChart($readings);

        // Step 7: Return chart data as JSON
        echo json_encode($chartData);
    }
}