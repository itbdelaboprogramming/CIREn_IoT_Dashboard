<?php require_once __DIR__ . '/layouts/header.php'; ?>

<!-- ESP32 Control Section -->
<div class="control-section">
    <div class="control-header">
        <h3>ESP32 Device Control</h3>
        <p>Send commands to the microcontroller</p>
    </div>
    <div class="control-buttons">
        <button type="button" class="btn-control btn-reset" onclick="sendCommand('reset')" id="btn-reset">
            <span class="btn-icon">&#x21BB;</span>
            Reset
        </button>
        <button type="button" class="btn-control btn-on" onclick="sendCommand('on')" id="btn-on">
            <span class="btn-icon">&#x2714;</span>
            Turn On
        </button>
        <button type="button" class="btn-control btn-off" onclick="sendCommand('off')" id="btn-off">
            <span class="btn-icon">&#x2716;</span>
            Turn Off
        </button>
    </div>
    <div id="command-notification" class="notification" style="display: none;"></div>
</div>

<!-- Filter Section -->
<div class="filter-section">
    <form method="POST" class="filter-form">
        <div class="form-group">
            <label for="device_id">Select Device:</label>
            <select name="device_id" id="device_id" required>
                <option value="">-- Choose a Device --</option>
                <?php foreach ($devices as $device): ?>
                    <option value="<?= htmlspecialchars($device['device_id']) ?>" 
                        <?= (isset($selectedDevice) && $selectedDevice == $device['device_id']) ? 'selected' : '' ?>>
                        <?= htmlspecialchars($device['device_name']) ?> 
                        (<?= htmlspecialchars($device['device_type']) ?>)
                    </option>
                <?php endforeach; ?>
            </select>
        </div>
        
        <div class="form-group">
            <label for="start_date">Start Date:</label>
            <input type="date" name="start_date" id="start_date" 
                   value="<?= htmlspecialchars($startDate) ?>" 
                   required>
        </div>
        
        <div class="form-group">
            <label for="end_date">End Date:</label>
            <input type="date" name="end_date" id="end_date" 
                   value="<?= htmlspecialchars($endDate) ?>" 
                   required>
        </div>
        
        <div class="form-group">
            <button type="submit" name="filter" class="btn-filter">
                Generate Chart
            </button>
        </div>
    </form>
</div>

<!-- Chart Section -->
<div class="chart-section">
    <?php if ($errorMessage): ?>
        <div class="alert alert-error">
            <?= htmlspecialchars($errorMessage) ?>
        </div>
    <?php elseif ($chartData): ?>
        <div class="device-info">
            <div class="device-icon">
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor">
                    <path d="M2 9a2 2 0 0 0-2 2v5a2 2 0 0 0 2 2h20a2 2 0 0 0 2-2v-5a2 2 0 0 0-2-2H2zm0-2h20a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H2a2 2 0 0 0-2 2v1a2 2 0 0 0 2 2z"/>
                </svg>
            </div>
            
            <div class="device-text">
                <span class="info-label">Monitoring Data For</span>
                <h3 class="device-name"><?= htmlspecialchars($deviceName) ?></h3>
            </div>
        </div>
                
        <div class="charts-row">
                
            <div class="chart-wrapper">
                <h4 class="chart-title">Temperature Readings</h4>
                <div class="chart-container">
                    <canvas id="temperatureChart"></canvas>
                </div>
            </div>
            
            <div class="chart-wrapper">
                <h4 class="chart-title">Vibration Readings</h4>
                <div class="chart-container">
                    <canvas id="vibrationChart"></canvas>
                </div>
            </div>
            
        </div>
    <?php else: ?>
        <div class="alert alert-info">
            Select a device and date range above to view sensor data visualization.
        </div>
    <?php endif; ?>
</div>

<script>
    // Chart data from PHP
    const chartData = <?= $chartDataJson ?>;
    
    // Render charts if data is available
    if (chartData) {
        // Separate data by sensor type
        const temperatureData = chartData.datasets.find(d => d.label.includes('Temperature'));
        const vibrationData = chartData.datasets.find(d => d.label.includes('Vibration'));
        
        // Common chart options
        const commonOptions = {
            responsive: true,
            maintainAspectRatio: false,
            interaction: {
                mode: 'index',
                intersect: false,
            },
            plugins: {
                legend: {
                    display: true,
                    position: 'top',
                },
                tooltip: {
                    callbacks: {
                        label: function(context) {
                            let label = context.dataset.label || '';
                            if (label) {
                                label += ': ';
                            }
                            if (context.parsed.y !== null) {
                                label += context.parsed.y.toFixed(2);
                            }
                            return label;
                        }
                    }
                }
            },
            scales: {
                x: {
                    display: true,
                    title: {
                        display: true,
                        text: 'Time',
                        font: {
                            size: 14,
                            weight: 'bold'
                        }
                    },
                    ticks: {
                        maxRotation: 45,
                        minRotation: 45
                    }
                },
                y: {
                    type: 'linear',
                    display: true,
                    position: 'left'
                }
            }
        };
        
        // Temperature Chart
        if (temperatureData) {
            const tempCtx = document.getElementById('temperatureChart').getContext('2d');
            new Chart(tempCtx, {
                type: 'line',
                data: {
                    labels: chartData.labels,
                    datasets: [{
                        ...temperatureData,
                        yAxisID: 'y',
                        fill: true,
                        tension: 0.4
                    }]
                },
                options: {
                    ...commonOptions,
                    plugins: {
                        ...commonOptions.plugins,
                        title: {
                            display: true,
                            text: 'Temperature Over Time',
                            font: {
                                size: 16,
                                weight: 'bold'
                            }
                        }
                    },
                    scales: {
                        ...commonOptions.scales,
                        y: {
                            ...commonOptions.scales.y,
                            title: {
                                display: true,
                                text: 'Temperature (°C)',
                                font: {
                                    size: 14,
                                    weight: 'bold'
                                },
                                color: 'rgb(255, 99, 132)'
                            },
                            ticks: {
                                color: 'rgb(255, 99, 132)'
                            }
                        }
                    }
                }
            });
        }
        
        // Vibration Chart
        if (vibrationData) {
            const vibCtx = document.getElementById('vibrationChart').getContext('2d');
            new Chart(vibCtx, {
                type: 'line',
                data: {
                    labels: chartData.labels,
                    datasets: [{
                        ...vibrationData,
                        yAxisID: 'y',
                        fill: true,
                        tension: 0.4
                    }]
                },
                options: {
                    ...commonOptions,
                    plugins: {
                        ...commonOptions.plugins,
                        title: {
                            display: true,
                            text: 'Vibration Over Time',
                            font: {
                                size: 16,
                                weight: 'bold'
                            }
                        }
                    },
                    scales: {
                        ...commonOptions.scales,
                        y: {
                            ...commonOptions.scales.y,
                            title: {
                                display: true,
                                text: 'Vibration (mm/s)',
                                font: {
                                    size: 14,
                                    weight: 'bold'
                                },
                                color: 'rgb(54, 162, 235)'
                            },
                            ticks: {
                                color: 'rgb(54, 162, 235)'
                            }
                        }
                    }
                }
            });
        }
    }

    /**
     * Send command to ESP32 microcontroller
     * Makes AJAX POST request to PHP backend which proxies to Flask API
     */
    function sendCommand(command) {
        // Get button element and notification element
        const btnId = 'btn-' + command;
        const btn = document.getElementById(btnId);
        const notification = document.getElementById('command-notification');

        // Disable all buttons during request
        const allButtons = document.querySelectorAll('.btn-control');
        allButtons.forEach(b => {
            b.disabled = true;
            b.classList.add('btn-loading');
        });

        // Show loading state on clicked button
        const originalText = btn.innerHTML;
        btn.innerHTML = '<span class="btn-icon">&#x23F3;</span> Sending...';

        // Prepare form data
        const formData = new FormData();
        formData.append('command', command);

        // Send AJAX request to PHP backend
        fetch('index.php?action=send-command', {
            method: 'POST',
            body: formData
        })
        .then(response => response.json())
        .then(data => {
            // Re-enable all buttons
            allButtons.forEach(b => {
                b.disabled = false;
                b.classList.remove('btn-loading');
            });

            // Restore original button text
            btn.innerHTML = originalText;

            // Display notification based on response
            if (data.status === 'success') {
                showNotification('Command "' + command + '" sent successfully!', 'success');
            } else {
                showNotification('Error: ' + data.message, 'error');
            }
        })
        .catch(error => {
            // Re-enable all buttons
            allButtons.forEach(b => {
                b.disabled = false;
                b.classList.remove('btn-loading');
            });

            // Restore original button text
            btn.innerHTML = originalText;

            // Show error notification
            showNotification('Network error. Unable to send command.', 'error');
            console.error('Command send error:', error);
        });
    }

    /**
     * Display notification message to user
     */
    function showNotification(message, type) {
        const notification = document.getElementById('command-notification');

        // Set message and styling
        notification.textContent = message;
        notification.className = 'notification notification-' + type;
        notification.style.display = 'block';

        // Auto-hide after 5 seconds
        setTimeout(function() {
            notification.style.display = 'none';
        }, 5000);
    }
</script>

<?php require_once __DIR__ . '/layouts/footer.php'; ?>