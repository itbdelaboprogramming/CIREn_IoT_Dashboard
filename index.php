<?php
/**
 * Front Controller - Entry Point
 * Routes all requests through a single entry point
 */

// Error reporting for development (disable in production)
error_reporting(E_ALL);
ini_set('display_errors', 1);

// Define base path
define('BASE_PATH', __DIR__);

// Autoload classes
spl_autoload_register(function ($class) {
    $paths = [
        BASE_PATH . '/includes/' . $class . '.php',
        BASE_PATH . '/controllers/' . $class . '.php'
    ];
    
    foreach ($paths as $path) {
        if (file_exists($path)) {
            require_once $path;
            return;
        }
    }
});

// Initialize database connection
try {
    Database::getInstance();
} catch (Exception $e) {
    die("Application Error: Unable to connect to database. Please check your configuration.");
}

// Simple routing
$action = $_GET['action'] ?? 'index';

$controller = new DashboardController();

// Route to appropriate action
switch ($action) {
    case 'index':
        $controller->index();
        break;
        
    case 'get-device-stats':
        $controller->getDeviceStats();
        break;
        
    case 'get-sensor-data':
        $controller->getSensorData();
        break;
        
    default:
        header("HTTP/1.0 404 Not Found");
        echo "404 - Page Not Found";
        break;
}