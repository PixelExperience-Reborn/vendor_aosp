#!/system/bin/sh
# SPDX-License-Identifier: Apache-2.0
#
# Enables the gestural navigation overlay while the setup wizard has not finished.
# The overlay of each mode is mutable, so Settings can still switch to three buttons
# (the three buttons overlay is installed next to the gestural one)
[ "$(/system/bin/settings get secure user_setup_complete)" = "1" ] && exit 0
n=0
while [ "$n" -lt 10 ]; do
    /system/bin/cmd overlay enable-exclusive --user 0 --category \
        com.android.internal.systemui.navbar.gestural && exit 0
    n=$((n + 1))
    sleep 3
done
exit 1
