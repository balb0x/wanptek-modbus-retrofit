// Event log: printed on the serial console as it happens and kept in a small ring for later.
#pragma once
#include <Arduino.h>

void ev(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
void evDump(Print &out);
// Copies the events newer than `afterSeq` into `fn` (oldest first); returns the last sequence number.
uint32_t evEach(uint32_t afterSeq, void (*fn)(uint32_t seq, uint32_t ms, const char *text, void *ctx), void *ctx);
