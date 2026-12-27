# Source this file before running tools/ncard/dsi.sh on a warm test cart.
# Start with the game selected and no existing save on a disposable journal.
export MELONDS_NCARD_KEYS=600:001,1440:008,1680:001,1920:008$(for i in $(seq 2220 90 14400); do printf ',%d:001' "$i";done)
export MELONDS_NCARD_KEYS="$MELONDS_NCARD_KEYS,14700:400,15000:080,15006:080,15012:080,15300:001,15900:001,16020:001"
if [ "${RELOAD:-0}" = 1 ]; then
    export MELONDS_NCARD_KEYS=1200:001,2100:008,2400:001,2700:008,3000:001,3420:001,3720:001
fi
