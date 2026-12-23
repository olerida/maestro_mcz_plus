# Changelog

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
