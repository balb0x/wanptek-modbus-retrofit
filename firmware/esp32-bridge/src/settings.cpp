#include "settings.h"

#include <Preferences.h>

Settings settings;

void settingsLoad() {
  Preferences p;
  p.begin("bridge", true);
  settings.baud = p.getLong("baud", settings.baud);
  settings.id = p.getInt("id", settings.id);
  settings.vLimit = p.getFloat("vlim", settings.vLimit);
  settings.iLimit = p.getFloat("ilim", settings.iLimit);
  settings.tripA = p.getFloat("trip", settings.tripA);
  settings.tripFilter = constrain(p.getInt("tripflt", settings.tripFilter), 0, 7);
  settings.autoArm = p.getBool("autoarm", settings.autoArm);
  p.end();
}

void settingsSave() {
  Preferences p;
  p.begin("bridge", false);
  p.putLong("baud", settings.baud);
  p.putInt("id", settings.id);
  p.putFloat("vlim", settings.vLimit);
  p.putFloat("ilim", settings.iLimit);
  p.putFloat("trip", settings.tripA);
  p.putInt("tripflt", settings.tripFilter);
  p.putBool("autoarm", settings.autoArm);
  p.end();
}
