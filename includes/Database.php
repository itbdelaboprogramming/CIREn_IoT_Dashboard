<?php
/**
 * Database Connection Class
 */

class Database {
    // Stores the PDO connection object
    private $connection;

    /**
     * Constructor - Executes automatically when Database object is instantiated
     * Example usage: $db = new Database();
     */
    public function __construct() {
        // Step 1: Load database configuration from config file
        // Config file returns an array containing host, database name, username, password, and options
        $config = require __DIR__ . '/../config/database.php';

        // Step 2: Build the DSN (Data Source Name) string
        // DSN specifies which database to connect to
        // Format example: "mysql:host=localhost;dbname=ciren_dashboard;charset=utf8mb4"
        $host = $config['host'];
        $database = $config['database'];
        $charset = $config['charset'];
        $dsn = "mysql:host=" . $host . ";dbname=" . $database . ";charset=" . $charset;

        // Step 3: Extract username and password from config
        $username = $config['username'];
        $password = $config['password'];
        $options = $config['options'];

        // Step 4: Attempt database connection
        // Try-catch block handles connection errors gracefully
        try {
            // Create new PDO connection object
            // PDO is PHP's modern database interface
            $this->connection = new PDO($dsn, $username, $password, $options);

        } catch (PDOException $e) {
            // Log error and terminate with user-friendly message if connection fails
            error_log("Database Connection Error: " . $e->getMessage());
            die("Error: Could not connect to database. Please check configuration.");
        }
    }

    /**
     * Get the PDO connection object
     * Returns database connection for use by other classes
     *
     * @return PDO Database connection object
     */
    public function getConnection() {
        return $this->connection;
    }
}