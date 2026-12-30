# Changelog

## 0.2.0

- Support Maestro MCZ 2.0.x with Home Assistant 2026.11.0 or later. Stable 1.9.x releases remain supported for Cloud.
- Update existing Plus entities from Maestro MCZ's live Cloud or Bluetooth readings. Keep their registry IDs and avoid creating new duplicates of native readings.
- Keep recipe readings, advanced recipe controls and feed screw preload controls available on an active Cloud connection for compatible models.
- Preserve compatible local readings in BLE mode and during failover. Cloud-only fields become unavailable while BLE is active and resume when Cloud publishes readings again.

## 0.1.5

- Fix the unavailable preload start button on M2+ stoves that report power code 1 after shutting down. Both live readings must explicitly report the off phase for this code.

## 0.1.4

- Add opt-in buttons to start and stop the stove's feed screw preload on compatible models.
- Report the preload request and configured duration as diagnostics.
- The Home Assistant controls have been tested with simulated stove responses.

## 0.1.3

- First GitHub release, with versioned Marketplace and HACS installation.
- Adds operating data and optional recipe controls through an existing Maestro MCZ integration.
- Includes MCZ brand images and English documentation.
- Recipe commands have been tested with simulations only; their effects on a physical stove have not been verified.
