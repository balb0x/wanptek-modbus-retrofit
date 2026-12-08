#include "events.h"

#include <stdarg.h>

namespace {
constexpr int N = 32;
constexpr int LEN = 96;
struct Entry {
  uint32_t seq, ms;
  char text[LEN];
};
Entry ring[N];
uint32_t lastSeq = 0;
portMUX_TYPE lock = portMUX_INITIALIZER_UNLOCKED;
}  // namespace

void ev(const char *fmt, ...) {
  char buf[LEN];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(buf, sizeof buf, fmt, ap);
  va_end(ap);
  uint32_t ms = millis();
  portENTER_CRITICAL(&lock);
  Entry &e = ring[lastSeq % N];
  e.seq = ++lastSeq;
  e.ms = ms;
  memcpy(e.text, buf, LEN);
  portEXIT_CRITICAL(&lock);
  Serial.printf("[%8.1f] %s\n", ms / 1000.0, buf);
}

uint32_t evEach(uint32_t afterSeq, void (*fn)(uint32_t, uint32_t, const char *, void *), void *ctx) {
  Entry copy[N];
  uint32_t last;
  portENTER_CRITICAL(&lock);
  memcpy(copy, ring, sizeof ring);
  last = lastSeq;
  portEXIT_CRITICAL(&lock);
  uint32_t first = last > N ? last - N + 1 : 1;
  if (afterSeq + 1 > first) first = afterSeq + 1;
  for (uint32_t s = first; s <= last; s++) {
    const Entry &e = copy[(s - 1) % N];
    fn(e.seq, e.ms, e.text, ctx);
  }
  return last;
}

void evDump(Print &out) {
  evEach(0, [](uint32_t, uint32_t ms, const char *t, void *o) {
    static_cast<Print *>(o)->printf("[%8.1f] %s\n", ms / 1000.0, t);
  }, &out);
}
