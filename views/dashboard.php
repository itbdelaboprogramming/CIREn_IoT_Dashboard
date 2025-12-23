<?php require_once __DIR__ . '/layouts/header.php'; ?>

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
</script>

<?php require_once __DIR__ . '/layouts/footer.php'; ?>