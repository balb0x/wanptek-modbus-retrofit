#include "ina226.h"

#include <Wire.h>

#include "config.h"

namespace ina {
namespace {

SemaphoreHandle_t busLock;
portMUX_TYPE dataLock = portMUX_INITIALIZER_UNLOCKED;

constexpr int AVG_N = 100;   // ~100 ms at 1 kHz
constexpr int PEAK_N = 20;   // window kept for the trip current

float ringI[AVG_N], ringV[AVG_N];
int ringPos = 0, ringFill = 0;
Reading current_{};
TripInfo trip_{};

Point hist[HISTORY_N];
uint32_t histSeq = 0;
portMUX_TYPE histLock = portMUX_INITIALIZER_UNLOCKED;
float accV = 0, accI = 0;
int accN = 0;

bool write16(uint8_t reg, uint16_t v) {
  Wire.beginTransmission(INA_ADDR);
  Wire.write(reg);
  Wire.write(v >> 8);
  Wire.write(v & 0xFF);
  return Wire.endTransmission() == 0;
}

bool read16(uint8_t reg, uint16_t &v) {
  Wire.beginTransmission(INA_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(INA_ADDR, (uint8_t)2) != 2) return false;
  v = (uint16_t)Wire.read() << 8;
  v |= Wire.read();
  return true;
}

struct Bus {
  Bus() { xSemaphoreTake(busLock, portMAX_DELAY); }
  ~Bus() { xSemaphoreGive(busLock); }
};

void task(void *) {
  bool alertWas = false;
  TickType_t wake = xTaskGetTickCount();
  for (;;) {
    vTaskDelayUntil(&wake, 1);
    uint16_t rs = 0, rb = 0;
    bool ok;
    {
      Bus b;
      ok = read16(0x01, rs) && read16(0x02, rb);
    }
    bool alert = !digitalRead(pins::ALERT);
    // The rings belong to this task only: compute outside the critical section
    float si = 0, sv = 0, pk = 0, pkShort = 0;
    if (ok) {
      ringI[ringPos] = (int16_t)rs * 2.5e-6f / SHUNT_OHM;
      ringV[ringPos] = rb * 1.25e-3f;
      ringPos = (ringPos + 1) % AVG_N;
      if (ringFill < AVG_N) ringFill++;
      for (int k = 0; k < ringFill; k++) {
        si += ringI[k];
        sv += ringV[k];
        float a = fabsf(ringI[k]);
        if (a > pk) pk = a;
      }
      for (int k = 1; k <= PEAK_N && k <= ringFill; k++) {
        float a = fabsf(ringI[(ringPos - k + AVG_N) % AVG_N]);
        if (a > pkShort) pkShort = a;
      }
    }
    portENTER_CRITICAL(&dataLock);
    current_.ok = ok;
    if (ok) {
      current_.samples++;
      current_.current = si / ringFill;
      current_.vbus = sv / ringFill;
      current_.vNow = ringV[(ringPos - 1 + AVG_N) % AVG_N];
      current_.iNow = ringI[(ringPos - 1 + AVG_N) % AVG_N];
      current_.peak = pk;
    }
    if (alert && !alertWas) trip_ = {true, pkShort, millis()};
    portEXIT_CRITICAL(&dataLock);
    if (ok) {
      accV += ringV[(ringPos - 1 + AVG_N) % AVG_N];
      accI += ringI[(ringPos - 1 + AVG_N) % AVG_N];
      if (++accN >= POINT_MS) {
        portENTER_CRITICAL(&histLock);
        Point &p = hist[histSeq % HISTORY_N];
        p.seq = ++histSeq;
        p.ms = millis();
        p.v = accV / accN;
        p.i = accI / accN;
        portEXIT_CRITICAL(&histLock);
        accV = accI = 0;
        accN = 0;
      }
    }
    alertWas = alert;
  }
}

}  // namespace

int history(uint32_t after, Point *out, int max, uint32_t &last) {
  portENTER_CRITICAL(&histLock);
  last = histSeq;
  uint32_t first = histSeq > HISTORY_N ? histSeq - HISTORY_N + 1 : 1;
  if (after + 1 > first) first = after + 1;
  int n = 0;
  for (uint32_t s = first; s <= histSeq && n < max; s++) out[n++] = hist[(s - 1) % HISTORY_N];
  portEXIT_CRITICAL(&histLock);
  return n;
}

bool begin() {
  busLock = xSemaphoreCreateMutex();
  Wire.begin(pins::SDA, pins::SCL, 400000);
  uint16_t man = 0;
  Bus b;
  if (!read16(0xFE, man) || man != 0x5449) return false;
  // AVG = 1, VBUSCT = VSHCT = 140 us, continuous shunt + bus: fastest hardware trip
  return write16(0x00, 0x4007);
}

void start() { xTaskCreatePinnedToCore(task, "ina", 4096, nullptr, 3, nullptr, 1); }

Reading read() {
  portENTER_CRITICAL(&dataLock);
  Reading r = current_;
  portEXIT_CRITICAL(&dataLock);
  return r;
}

TripInfo lastTrip() {
  portENTER_CRITICAL(&dataLock);
  TripInfo t = trip_;
  portEXIT_CRITICAL(&dataLock);
  return t;
}

bool setTrip(float amps) {
  Bus b;
  if (amps <= 0) return write16(0x06, 0x0000);
  long lsb = lroundf(amps * SHUNT_OHM / 2.5e-6f);
  if (lsb > 32767) lsb = 32767;
  // Limit first, then SOL + LEN (latched), ALERT active low
  return write16(0x07, (uint16_t)lsb) && write16(0x06, 0x8001);
}

int filterCode(float ms) {
  int best = 0;
  for (int k = 1; k < FILTER_N; k++)
    if (fabsf(FILTER_MS[k] - ms) < fabsf(FILTER_MS[best] - ms)) best = k;
  return best;
}

bool setFilter(int code) {
  if (code < 0 || code >= FILTER_N) return false;
  Bus b;
  // AVG = 1, VBUSCT = 140 us, VSHCT = filter, continuous shunt + bus
  return write16(0x00, 0x4000 | (code << 3) | 0x7);
}

bool alertActive() { return !digitalRead(pins::ALERT); }

bool clearLatch() {
  uint16_t me;
  Bus b;
  return read16(0x06, me);
}

}  // namespace ina
