# Source in a fresh shell before launching a disposable, warm virtual cart.
# The browser must already highlight the revision-zero title. The first
# run requires a blank save. Use RELOAD=1 only on a copy of the saved journal.
export MELONDS_NCARD_ACTIVITY=1
export MELONDS_NCARD_KEYS='900:001,2100:008,2520:001,2940:008,3300:001,4080:001,4740:001'
if [ "${RELOAD:-0}" != 1 ]; then
    export MELONDS_NCARD_KEYS="$MELONDS_NCARD_KEYS$(printf ',%d:001' $(seq 5100 100 23300))"
    export MELONDS_NCARD_KEYS="$MELONDS_NCARD_KEYS,24600:400,25020:080,25440:080,26040:001,26640:001,27240:001,27840:001"
fi
