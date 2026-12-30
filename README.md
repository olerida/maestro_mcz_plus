# Maestro MCZ Plus

<img src="custom_components/maestro_mcz_plus/brand/logo.png" alt="MCZ" width="192">

[![Open in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=olerida&repository=maestro_mcz_plus&category=integration)
[![Add integration to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=maestro_mcz_plus)

> [!WARNING]
> Normal mode is read-only. Advanced options enable changes to stove combustion settings and are intended only for technicians or users with advanced knowledge. Commands have been tested in simulations; their effect on a physical stove has not yet been verified.

Maestro MCZ Plus is a community integration for Home Assistant that adds operating data and recipe settings for MCZ Maestro stoves. It uses an existing [Maestro MCZ](https://github.com/Robbe-B/maestro_mcz) account and connection. This project is independent and is not affiliated with or endorsed by MCZ Group.

## Installation

### Prerequisites

1. Use **Home Assistant 2026.11.0 or newer** with a stable **Maestro MCZ 2.0.x** release. Stable **Maestro MCZ 1.9.x** releases also work in Cloud mode. Install the upstream release ZIP when installing manually.
2. Configure your Maestro account and stove in Maestro MCZ. Bluetooth requires a compatible, paired M2 stove and a Home Assistant Bluetooth adapter or proxy. The initial account and stove setup still uses Cloud.

### Home Assistant Marketplace

This public repository can be added by link. It is not listed in the default Marketplace catalog. Availability and installation through Marketplace have not yet been verified end to end.

1. In Home Assistant 2026.11 or later, open **Settings → Marketplace**, select **Add from link**, and enter `https://github.com/olerida/maestro_mcz_plus`. Select **Integration** if asked. The Marketplace button above opens the same flow.
2. Open **Maestro MCZ Plus**, select **Install**, and follow any restart prompt.
3. Select the **Add integration** button above, or go to **Settings → Devices & services → Add integration** and search for **Maestro MCZ Plus**. Select the account already configured in Maestro MCZ.

### Manual installation

1. Copy `custom_components/maestro_mcz_plus` from the repository or installation ZIP into your Home Assistant configuration's `custom_components` directory. Create that directory if necessary.
2. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration**, select **Maestro MCZ Plus**, and choose your existing Maestro MCZ account.

If you already use **Maestro MCZ Extra Sensors** or **Maestro MCZ Recipes**, this integration creates new entities. Review automations and dashboards that use the old entities before disabling those integrations.

## Operating data

Depending on the stove model, entities can include exhaust and board temperatures, operating phase, active power, exhaust fan and auger speeds, and brazier cleaning times. Entities appear as the source integration receives the data. Updates follow Maestro MCZ's interval and may differ from the official app.

If the stove reports them, **Auger preload request** and **Configured auger preload duration** appear as diagnostic entities. The duration is the stove's configured cycle length in seconds. The operating phase shows when the stove is loading the feed screw.

### Connection modes

Select the connection mode per stove in [Maestro MCZ](https://github.com/Robbe-B/maestro_mcz/blob/2.0.0/docs/configuration.md). Plus follows the current transport and uses the same stove and existing Plus entity IDs.

| Maestro MCZ mode | What Plus can provide |
| --- | --- |
| Cloud only | Existing Cloud telemetry, recipe readings and optional recipe and preload controls, as reported by the model. This is the mode for M1 stoves. |
| Cloud with BLE failover | The full set while Cloud is active. During BLE failover, the local readings listed below remain available. Cloud-only fields and controls resume after Cloud reconnects and supplies fresh replies. |
| BLE with Cloud failover | Local readings while BLE is active. The full set is available during Cloud fallback once fresh replies arrive. |
| BLE only | Local readings for supported models, including startup from a saved stove model. |

With **BLE active**, Plus can retain existing entities for operating phase and mode, alarm status and last alarm, exhaust and board temperatures, actual exhaust fan and feed screw speeds, time until maintenance and HYDRO temperatures. It can also retain readings for supported room targets, manual power setting, Start / Stop, timer enable, tones, temperature margins and ignition and shutdown delays. The values come from the corresponding Maestro MCZ features, which depend on the model, fresh BLE data and installed equipment. Phase and mode may use Maestro MCZ's normalized values in BLE.

**Cloud-only** features include Active, Pellet and Adaptive recipes (read and write), feed screw preload start and stop, and preload request and duration. Extra fields without a matching BLE reading also require Cloud. Examples include actual power and its duration, requested motor speeds, Active pressure readings and brazier cleaning timers. A BLE phase may still show `feed-screw-loading` if the stove reports it.

Equivalent native entities are used for new installs when Maestro MCZ already exposes the reading. Previously registered Plus entities keep their IDs and receive the matched BLE reading when available. A connection change may briefly make readings and controls unavailable while Maestro MCZ establishes the new connection. Plus never submits a Cloud control during BLE operation.

## Feed screw preload

With an active Cloud connection, go to **Settings → Devices & services → Maestro MCZ Plus → Configure** and select your stove under **Feed screw preload controls**. Enable this only for a stove you have verified rejects remote preload start commands while running or cooling and accepts early cancellation from the app. The option only lists stoves that advertise the recognized preload command.

**Start feed screw preload** requires a recent report that the stove is fully off, with the exhaust fan and feed screw stopped. The button refreshes the stove again before sending the command. **Stop feed screw preload** is available during loading, including while a start is awaiting confirmation. The stove controls the cycle length. Use the buttons while present, following the instructions in your stove's manual. If Home Assistant cannot confirm a stop, check the panel and stop the cycle there if it is still running.

## Recipes

Active, Pellet and Adaptive mode values appear when the active Cloud connection reports them. A technician can enable recipe controls under **Settings → Devices & services → Maestro MCZ Plus → Configure**. Controls are offered only for recognized model and parameter combinations. Numeric values change in steps of one within the limits provided by the model.

Commands have been tested with simulations only. Verify real changes in the official app or on the stove. The integration reports an error if the source does not return the requested values after a command. When changing one Active setting, the other is preserved from the latest reading; avoid changing Active settings from two clients at the same time.

After reloading or updating Maestro MCZ, reload Maestro MCZ Plus as well to reconnect its entities to the source.

## Troubleshooting

- **No account available:** configure Maestro MCZ first and ensure the account is loaded and detects at least one stove.
- **Missing readings or controls:** availability depends on data and metadata provided by the stove and the source integration. Controls require the advanced option and recognized settings.
- **Data unavailable after reloading Maestro MCZ:** reload Maestro MCZ Plus from its menu under Devices & services.
- **A change is not confirmed:** check the official app or stove before trying again. Commands have only been validated in simulations.

## Removal

Under **Settings → Devices & services**, open the Maestro MCZ Plus menu and select **Delete**. For a manual installation, also remove `custom_components/maestro_mcz_plus` and restart Home Assistant. If installed with Marketplace or HACS, uninstall it there and follow the restart prompt. Maestro MCZ and its devices are retained.

## macOS preview and build

Craft Anything can open `dist/Maestro MCZ Plus Preview.app` to display simulated stove readings and recipes. The real stove connection is made through Home Assistant.

To build the installation ZIP and macOS preview, set up the Python test environment in `requirements-test.txt`, install Xcode command line tools, and run `./build.sh`.

Run `python -m pytest -p pytest_homeassistant` to test against Home Assistant 2026.11.0. To check the actual upstream code, extract the Maestro MCZ release ZIP to a directory named `maestro_mcz` and set `MAESTRO_MCZ_TEST_SOURCE` to that directory. The same tests exercise 1.9.0 over simulated Cloud and 2.0.0 over simulated Cloud and BLE captures.

## Code and license

[Maestro+ 5.8.0 mechanics](MECHANICS.md) documents the recipe limits, command format and telemetry found in the app. Compatibility with other stoves depends on the data and metadata available from Maestro MCZ.

The code is distributed under the [MIT license](LICENSE). MCZ and its logos belong to their respective owner and are not covered by the MIT license.
