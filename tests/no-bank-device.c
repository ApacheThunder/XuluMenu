// The ordinary save tests must never access raw bank storage.
#include "native/banked.h"
#include <assert.h>
bool bank_open(struct bank_device *dev)
{
    (void)dev;
    assert(0);
    return false;
}
bool xulu_confirm_unpatched(void)
{
    assert(0);
    return false;
}
