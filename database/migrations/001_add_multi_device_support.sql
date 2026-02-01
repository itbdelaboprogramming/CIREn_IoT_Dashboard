-- Migration: Add Multi-Device ESP-NOW Gateway Support
-- Date: 2026-01-22
-- Description: Adds MAC address tracking, gateway flag, and last seen timestamp to device table

-- Add new columns to device table
ALTER TABLE device
    ADD COLUMN device_mac VARCHAR(17) UNIQUE AFTER device_id,
    ADD COLUMN is_gateway BOOLEAN DEFAULT FALSE AFTER device_type,
    ADD COLUMN last_seen DATETIME NULL AFTER is_gateway;

-- Create index on device_mac for fast lookups
CREATE INDEX idx_device_mac ON device(device_mac);

-- Create index on measurement timestamp for performance
CREATE INDEX idx_measurement_timestamp ON measurement(`timestamp`);

-- Update existing device with legacy MAC placeholder
-- This ensures backward compatibility with existing data
UPDATE device
SET device_mac = 'LEGACY:00:00:00:01',
    last_seen = NOW()
WHERE device_id = 1 AND device_mac IS NULL;

-- Verification queries (uncomment to run after migration)
-- SELECT * FROM device;
-- SHOW INDEX FROM device;
-- SHOW INDEX FROM measurement;
