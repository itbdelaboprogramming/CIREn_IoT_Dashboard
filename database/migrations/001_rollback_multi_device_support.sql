-- Rollback Migration: Remove Multi-Device ESP-NOW Gateway Support
-- Date: 2026-01-22
-- Description: Removes MAC address tracking, gateway flag, and last seen columns

-- Drop indexes first
DROP INDEX IF EXISTS idx_device_mac ON device;
DROP INDEX IF EXISTS idx_measurement_timestamp ON measurement;

-- Remove columns from device table
ALTER TABLE device
    DROP COLUMN IF EXISTS last_seen,
    DROP COLUMN IF EXISTS is_gateway,
    DROP COLUMN IF EXISTS device_mac;

-- Verification
-- SELECT * FROM device;
