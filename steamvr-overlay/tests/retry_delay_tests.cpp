#include "../src/core/retry_delay.h"

#include "check.h"

using std::chrono::seconds;

void test_retry_delay() {
    ksub::RetryDelay delay;
    for (const int expected : {1, 2, 4, 8, 16, 30, 30}) {
        CHECK(delay.next() == seconds(expected));
    }
    delay.reset();
    CHECK(delay.next() == seconds(1));
    CHECK(delay.next() == seconds(2));
}
