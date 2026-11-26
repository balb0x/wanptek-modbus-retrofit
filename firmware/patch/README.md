# Modbus-RTU patch for the APS3010 (MS51FB9AE)

Adds a Modbus-RTU slave on UART1 (header pins S = RX, D = TX) to the **original** firmware, using the free flash
at `0x2100`. The rest of the firmware and the factory calibration are left untouched. Read the
[write-up](../../docs/index.md) first.

**No firmware binaries are distributed here.** You need your own dump of your own supply (see
`../icp-esp32/`).

## Requirements

- [SDCC](https://sdcc.sourceforge.net/) 4.x: `sdas8051`, `sdld` and the `s51` simulator for the tests.
- Python 3.

## Build

```sh
sdas8051 -losg modbus_patch.asm                     # -> modbus_patch.rel/.lst/.sym
sdld -i -m modbus_patch.ihx modbus_patch.rel        # -> modbus_patch.ihx + modbus_patch.map
python build_image.py path/to/your_dump.bin firmware_modbus.bin
```

`build_image.py` refuses to produce an image if:

- the dump isn't exactly 16 KB;
- any byte the patch would occupy isn't `0xFF`;
- any of the four hook locations doesn't contain the exact original bytes (`02 03 C3`, `12 20 12`, `02 00 34`,
  `30 82 71`), which means a different firmware version;
- anything outside the patch area and the 12 hook bytes would change.

It prints the patch range, the hooks and the SHA-256 of the image. The hash depends on your dump, because
calibration and log data differ between units.

## Tests (simulator)

`test_sim.py` (22 cases: reads, writes, coils, exceptions, CRC and ID filtering, both byte orders) and
`isr_test.py` (7 cases: receive and transmit path in the Timer2 hook) run the image in `s51`. Both expect an
Intel HEX of the full patched image named `firmware_modbus.ihx` in this folder. The path to `s51.exe` is set at
the top of each script.

## Flashing

Writing over ICP is **irreversible** for the factory firmware if you lose your dump. Keep two copies of the dump
and check they match (apart from the small log area near the end of flash), and run the simulator tests before
writing anything. Then use the ICP client's write option with `firmware_modbus.bin`.

## Protocol

Wanptek "PC Console 4.1": 8N1, ID and baud rate taken from the supply's setup menu (options 1 and 5).

| Function | Range | Notes |
|---|---|---|
| `0x03` read registers | 0–7 | status 0, status 1, V, I, V set, I set, V max, I max |
| `0x10` write registers | 0–2 | control (bit 8 output), V set (10 mV), I set (1 mA) |
| `0x01` read coils | 0–5 | output, OCP, lock, big-endian, CC, alarm |
| `0x05` write coil | 0 | output on/off (coils 1 and 2 are accepted without effect) |

Exceptions: `01` illegal function, `02` illegal address, `03` illegal value, `06` busy (the setup menu is
open). V/I values follow the byte order chosen in menu option 6, and status words are always big-endian.

Source comments are in Spanish.
