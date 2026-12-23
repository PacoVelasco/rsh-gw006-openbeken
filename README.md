# RSH-GW006 to OpenBeken

Turn the **RSH-GW006** Zigbee gateway (board `RSH-GW006-TYPE-C-V1.0`) into a local Zigbee
coordinator for Home Assistant, entirely from Linux and without the vendor's cloud.

Done on **one** unit on 2026-12-23: backup, flashing, serial bridge, and a TS011F plug paired
in ZHA. Based on this Elektroda topic:
<https://www.elektroda.com/rtvforum/topic4127578.html>.

**Not tested:** restoring the backup, updating the ZS3L, and Zigbee2MQTT.

> **Unofficial project**, not affiliated with the manufacturer. Opening and modifying the
> gateway can brick it and void the warranty. Use at your own risk.

The scripts here are a tidied version of the ones used on that unit. This version has been
tested with the simulator in `tests/`, but **not again on hardware**.

After the conversion the gateway **no longer works with the vendor's app**, and your Zigbee
devices must be paired again.

## Hardware

| Module | Role | Chip | Notes |
|---|---|---|---|
| WBRG1 | WiFi/BT | RTL8720D | 8 MB flash (ID `68 40 17`). OpenBeken goes here |
| ZS3L | Zigbee | EFR32MG21 | Stock firmware: EmberZNet 6.5.5.0 (EZSP v7) |

### Pinout

Hold the board with the USB-C on the right and the WBRG1 antenna at the bottom. P1 is then at
the bottom right.

| P1 | Signal | Position |
|---|---|---|
| 1 | ENABLE | bottom, next to the "P1" label |
| 2 | Log RX | |
| 3 | Log TX | |
| 4 | GND | top, towards the USB-C |

- **P1 has no 3V3.** It is on P2 (1 RX1, 2 TX1, 3 GND, 4 3V3).
- The button on the board goes to PB23. It is not a reset.
- P3 (ZS3L): SWDIO, SWCLK, RST2, GND, RST, TXD, RXD.

## What you need

- A **3.3 V** USB-UART adapter. Used here: a CH340G "USB to ESP-01 Adapter".
- A 2k2 to 4k7 resistor. Used here: 3k3.
- A 4-pin header, Dupont wires, a soldering iron and a multimeter.

## 1. Wiring

![Wiring between P1 and the adapter](img/wiring.svg)

| Adapter | P1 |
|---|---|
| GND | 4 GND |
| RX (input) | 3 Log TX |
| TX (output) | 2 Log RX |
| 3V3 / VCC | **not connected** |
| loose wire | 1 ENABLE |

Power the gateway from its own **USB-C**.

> **ESP-01 adapters:** the holes are named from the ESP-01 side, so they are already crossed:
> hole **TX** goes to Log TX and hole **RX** to Log RX. Set the switch to **UART**.

Before powering up:

1. Neighbouring P1 pins must not have continuity between them.
2. With only the adapter plugged in, its data output must read about 3.3 V to GND, never 5 V.
3. Check the three wires for continuity from end to end.

The gateway's USB shell is GND. The adapter's shell may not be.

## 2. Software

```bash
sudo usermod -aG dialout $USER     # then log out and back in
git clone https://github.com/PacoVelasco/rsh-gw006-openbeken && cd rsh-gw006-openbeken
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python tests/run.py       # optional: test against a simulated chip
```

It uses [ltchiptool PR 98](https://github.com/libretiny-eu/ltchiptool/pull/98), not merged at
the time of writing. Installed this way, the `ltchiptool` command itself fails because
LibreTiny data files are missing. The scripts here call its RTL8720D module directly.

`requirements.txt` pins commit `c817cb9`, which skips stray bytes from the loader that caused
read retries after writing. The gateway itself was converted with the previous one, `a992959`;
`c817cb9` has only been tested here with the simulator.

## 3. Download mode

![Resistor between TX and GND, on the back of the adapter](img/resistor.svg)

![Touch and release ENABLE](img/enable.svg)

With the adapter and the gateway both plugged in:

1. Connect **Log TX to GND** through the resistor.
2. Touch **ENABLE to GND** for a second, then release it.
3. Wait a second and **remove the resistor**.

The LEDs stay off, which is normal. If the gateway boots as usual, try again. The boot ROM
sends `0x15` bytes at 115200 baud while it waits.

## 4. Backup

```bash
venv/bin/python backup.py
```

Waits for download mode, reads the whole **8 MB (`0x800000`)** twice and compares both copies.
It takes about 8 minutes at 460800 baud and resumes if interrupted. The copies are saved in
`backup/`. If you get errors, try `-b 115200`.

Keep a copy somewhere else. **Never publish it:** it may contain your WiFi key and account
credentials.

## 5. Flash OpenBeken

Download `OpenRTL8720D_<version>.bin` (not `_ota.img`) from the
[releases](https://github.com/openshwprojects/OpenBK7231T_App/releases). Used here: 1.18.329.

```bash
venv/bin/python flash.py OpenRTL8720D_1.18.329.bin
```

Writes at `0x0`, verifies every block and reads everything back (about 3.5 minutes). It refuses
to write without a valid backup or if the flash chip is not the same one.

Then pulse ENABLE again **without the resistor**.

## 6. Configure OpenBeken

1. Join the open WiFi network `OpenRTL8720D_XXXXXXXX` and open `http://192.168.4.1`.
2. **Config → Configure WiFi**: enter your network. If you set a web password, the user is `admin`.
3. Restart, and reserve its IP address in your router.
4. Pins: **PA25** (25) `LED` channel 1, **PB22** (54) `WifiLED`, **PB23** (55) `Btn_n`.
5. Startup command:

```
backlog startDriver uarttcp 115200 512 1 1; SetChannelLabel 1 "Bridge Connection"; SetChannelVisible 1 0; SetChannelType 1 OpenClosed_Inv
```

The last `1` of `uarttcp` enables **hardware flow control**. The bridge listens on port **8888**.

## 7. Home Assistant (ZHA)

It works **with the stock Zigbee firmware**, so there is no need to flash the ZS3L.

- Radio type: **EZSP**
- Path: `socket://<IP>:8888` (`tcp://` is the Zigbee2MQTT format)
- 115200, flow control: none (the gateway handles it)
- Create a new network

## 8. Updating the ZS3L (optional, not tested)

Only needed for Zigbee2MQTT with `adapter: ember`. According to the schematic in the Elektroda
topic, the ZS3L reset on this board only goes to P3, so OpenBeken could not reset it. If the
update fails, you may have to solder to P3 (UART or SWD).

Firmware 8.2.2.0 and an over-the-network method for another WBRG1 + ZS3L gateway:
<https://github.com/dzerik/zs3l-ncp-flash-over-network>

## Troubleshooting

| Symptom | Cause |
|---|---|
| No LEDs, no data | The gateway has no power: the adapter does not feed it |
| Enters download mode but does not answer | Loose wire on **Log RX** |
| Turns off when ENABLE is touched | Normal |
| No `0x15` bytes after a backup | The loader is still in RAM and stays silent; the scripts talk to it directly |
| The web page returns 401 | It has a password; the user is `admin` |

## Credits

- [Elektroda topic](https://www.elektroda.com/rtvforum/topic4127578.html): pinout, schematic and original method.
- [OpenBeken](https://github.com/openshwprojects/OpenBK7231T_App): the firmware.
- [ltchiptool](https://github.com/libretiny-eu/ltchiptool) and the author of [PR 98](https://github.com/libretiny-eu/ltchiptool/pull/98): RTL8720D access.
- [zs3l-ncp-flash-over-network](https://github.com/dzerik/zs3l-ncp-flash-over-network): flow control explanation.

No third-party firmware is included. Trademarks belong to their owners. Code, guide and
drawings: [MIT license](LICENSE).
