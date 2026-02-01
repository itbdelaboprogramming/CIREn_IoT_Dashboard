<?php
/**
 * Front Controller - Entry Point
 * Routes all requests through a single entry point
 */

// Enable error reporting for development
// IMPORTANT: Disable these in production for security
error_reporting(E_ALL);
ini_set('display_errors', 1);

// Define base path constant for easier file referencing
define('BASE_PATH', __DIR__);

// ============================================
// Step 1: Include all required files explicitly
// ============================================
// Instead of using autoloader, explicitly require each file
// This makes it clear which files are being loaded

// Include database connection class
require_once BASE_PATH . '/includes/Database.php';

// Include model classes (for database operations)
require_once BASE_PATH . '/includes/Device.php';
require_once BASE_PATH . '/includes/SensorReading.php';

// Include controller class (for handling page logic)
require_once BASE_PATH . '/controllers/DashboardController.php';

// ============================================
// Step 2: Initialize database connection
// ============================================
// Try to connect to database and handle errors
try {
    // Create a new Database object
    // The connection happens automatically in the constructor
    $database = new Database();
} catch (Exception $e) {
    // If connection fails, stop execution and show error message
    die("Application Error: Unable to connect to database. Please check configuration.");
}

// ============================================
// Step 3: Determine which action to perform
// ============================================
// Check if 'action' parameter exists in URL
// Example: index.php?action=get-device-stats
if (isset($_GET['action'])) {
    $action = $_GET['action'];
} else {
    // If no action specified, default to 'index' (main page)
    $action = 'index';
}

// ============================================
// Step 4: Create controller object
// ============================================
// Controller handles all page logic
$controller = new DashboardController();

// ============================================
// Step 5: Route to appropriate action based on URL parameter
// ============================================
// Switch statement determines which controller method to call
switch ($action) {
    case 'index':
        // Main dashboard page
        $controller->index();
        break;

    case 'get-device-stats':
        // AJAX endpoint - returns device statistics as JSON
        $controller->getDeviceStats();
        break;

    case 'get-sensor-data':
        // AJAX endpoint - returns sensor data as JSON
        $controller->getSensorData();
        break;

    case 'send-command':
        // AJAX endpoint - sends command to ESP32 via Flask API
        $controller->sendCommand();
        break;

    default:
        // If action is not recognized, show 404 error
        header("HTTP/1.0 404 Not Found");
        echo "404 - Page Not Found";
        break;
}