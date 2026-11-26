# ESP32 as a Nuvoton ICP programmer

A patch for [nikitalita/NuMicro-8051-prog](https://github.com/nikitalita/NuMicro-8051-prog) (MIT). It runs the
ISP-to-ICP bridge sketch on an **ESP32** instead of an Arduino. Tested with an MS51FB9AE.

| ESP32 | Target |
|---|---|
| GPIO25 | ICP_DAT (`D` on the APS3010 header) |
| GPIO26 | ICP_CLK (`S`) |
| GPIO27 | nRESET (`R`) |
| GND | GND (`G`) |

Both sides run at 3.3 V, so no level shifting is needed. The commit the patch applies to is in
`NuMicro-8051-prog_base_commit.txt`.

```sh
git clone https://github.com/nikitalita/NuMicro-8051-prog
cd NuMicro-8051-prog
git checkout $(head -n 1 ../NuMicro-8051-prog_base_commit.txt)
git apply ../NuMicro-8051-prog_esp32.patch
```

The patch also comments out two unused imports (`curses`, `zmq`) so the client runs on Windows.

Flash the sketch to the ESP32, then use the Python client from the repository root:

```sh
python -m nuvoprogpy.nuvoispy -p COMx -u              # device ID and config (read-only)
python -m nuvoprogpy.nuvoispy -p COMx -r dump.bin     # dump APROM (read-only)
```

The write, erase, lock and config options are irreversible on a chip that holds factory calibration. Don't
use them until you have a verified dump.
