# PlatformIO post-script (the platform builder resets UPLOADERFLAGS, so it must run after it): for OTA uploads, takes the password from WANPTEK_OTA_PASS (environment) or,
# failing that, from the local .env file next to platformio.ini (not committed).
import os

Import("env")  # noqa: F821  (provided by PlatformIO)

if env.GetProjectOption("upload_protocol", "") == "espota":  # noqa: F821
    pw = os.environ.get("WANPTEK_OTA_PASS", "")
    path = os.path.join(env.subst("$PROJECT_DIR"), ".env")  # noqa: F821
    if not pw and os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                key, _, value = line.strip().partition("=")
                if key == "WANPTEK_OTA_PASS":
                    pw = value.strip()
    if not pw:
        print("WARNING: no OTA password (WANPTEK_OTA_PASS in the environment or in .env)")
    else:
        env.Append(UPLOADERFLAGS=["--auth=" + pw])  # noqa: F821
