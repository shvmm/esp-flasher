# ESP firmware installer

Open the [web flasher](https://shvmm.github.io/esp-flasher/) in desktop Chrome or Edge and connect your board with a USB data cable. Choose the firmware and board profile, then select **Connect and install**. The installer checks the chip family before writing and shows the flash log throughout the install.

| Firmware | Board profile |
| --- | --- |
| MLX90640 WebUSB thermal camera | Seeed XIAO ESP32-S3, 8 MB flash. For the sensor, use D4 for SDA, D5 for SCL, 3.3 V, and ground. After installation, open the [WebUSB thermal viewer](https://shvmm.github.io/thermal-usb/). |
| Serial echo test | ESP32-S3 over native USB or classic ESP32 over UART0. Each image uses a 2 MB flash layout. Open a serial terminal at 115200 baud and send a line ending in Enter. |
| IR receiver (GPIO9) | ESP32-S3 over native USB. Connect the output of a 3.3 V-safe, active-low demodulating IR receiver to GPIO9, then select the native USB serial port in IR Code Studio. |
| ICS-43434 24-bit USB microphone | Seeed XIAO ESP32-S3, 8 MB flash. Connect WS to D8, SD to D9, SCK to D10, and LR to D3. After flashing, select the UAC2 microphone in your system or recording app. To reflash, hold BOOT and tap RESET. |
| MLX90640 USB webcam (UVC) | Seeed XIAO ESP32-S3, 8 MB flash. Connect SDA to D4, SCL to D5, 3.3 V and ground. Open the thermal video in a webcam app. A CDC-ACM port provides serial controls. |

Installing a merged image replaces the existing firmware and can overwrite saved settings. For a manual install, use the appropriate merged `.bin` from [GitHub Releases](https://github.com/shvmm/esp-flasher/releases) at flash offset `0x0`.

## Publish or roll back a build

1. Build the firmware with ESP-IDF. Run `python tools/package_firmware.py --name "Firmware name" --version 0.2.0 --out build/release PATH_TO_IDF_BUILD` in an environment with `esptool` installed. The script merges using the build's `flasher_args.json` and writes `build-info.json` with the SHA-256 and flash layout.
2. Publish the binary as an asset on a new GitHub Release. Use a descriptive file name for the firmware and board, especially when several builds target the same chip family. Include release notes, checksums, and any required notices.
3. Add or update one entry per firmware and board in `catalog.json`. Pin `release`, `asset` and `sha256` to the exact published build. Record the installed binary's `version`, `chip`, `flash_mb`, `partition_offset`, and `app_offset`. ESP32 and ESP32-S3 are currently supported. A new chip family needs a verified header ID and bootloader address in `tools/build_site.py` and support in the bundled installer and packaging tool.
4. Merge the catalog update to `main`. The Pages workflow verifies the asset SHA-256, the ESP image headers, the bootloader flash size, and the app partition offset. It publishes the site, generated catalog, install manifests, and selected binary copies together. Check the workflow and the public site after the run.

To roll back, restore the previous catalog entry and merge it to `main`. Keep each published release asset and its versioned path unchanged. Earlier builds remain available from GitHub Releases.

## Render the site locally

```sh
python tools/build_site.py build/preview
python -m http.server 8000 --bind 127.0.0.1 --directory build/preview
```

Open `http://localhost:8000/`. For work in progress, add `--assets PATH_TO_LOCAL_RELEASE_FILES` to the first command to use local binaries with matching names and checksums. Choose a new output directory each time.

The bundled ESP Web Tools 10.5.2 includes a [patch for visible flash logs and native USB reset handling](tools/esp-web-tools-10.5.2-log.patch). Its license is [next to the browser bundle](site/vendor/esp-web-tools-10.5.2-log1/LICENSE). Thermal firmware notices are in [licenses/thermal-webusb](licenses/thermal-webusb).
