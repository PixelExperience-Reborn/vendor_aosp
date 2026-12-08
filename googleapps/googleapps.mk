# SPDX-FileCopyrightText: PixelExperience-Reborn
# SPDX-License-Identifier: Apache-2.0
#
# Google apps of the GApps edition, as on Pixel: Phone, Messages, Contacts,
# Calendar, Clock, Photos, Chrome and the Google WebView. Each one overrides
# the AOSP app it replaces, so these are not installed: Dialer, messaging,
# Contacts, Calendar, DeskClock, Gallery2, Browser2 (WebView Browser Tester)
# and webview (AOSP WebView).
#
# The files are reproduced from the official Pixel OTA pinned in
# google-apps-source.json by extract_google_apps.py (the build script runs it
# before lunch and stops when it fails); config/common.mk includes this file
# only once they are there. Phone needs com.google.android.dialer.support,
# which MindTheGapps installs.

PRODUCT_PACKAGES += \
    CalendarGooglePrebuilt \
    Chrome-Stub \
    GoogleContacts \
    GoogleDialer \
    Photos \
    PrebuiltBugle \
    PrebuiltDeskClockGoogle \
    TrichromeLibrary-Stub \
    WebViewGoogle-Stub

# Chrome, its Trichrome library and the Google WebView: the stub APKs above
# and the compressed APKs next to them, which the package manager decompresses
# to /data on the first boot (product/app/<name>/<name>.apk.gz next to
# product/app/<name>-Stub), as on Pixel.
PRODUCT_COPY_FILES += \
    vendor/aosp/googleapps/proprietary/Chrome/Chrome.apk.gz:$(TARGET_COPY_OUT_PRODUCT)/app/Chrome/Chrome.apk.gz \
    vendor/aosp/googleapps/proprietary/TrichromeLibrary/TrichromeLibrary.apk.gz:$(TARGET_COPY_OUT_PRODUCT)/app/TrichromeLibrary/TrichromeLibrary.apk.gz \
    vendor/aosp/googleapps/proprietary/WebViewGoogle/WebViewGoogle.apk.gz:$(TARGET_COPY_OUT_PRODUCT)/app/WebViewGoogle/WebViewGoogle.apk.gz

# Privileged permissions of Phone, Messages and Clock, and the apps that are
# not "stopped" on the first boot, as on Pixel.
PRODUCT_PACKAGES += \
    privapp-permissions-google-apps.xml \
    initial-package-stopped-states-google-apps.xml

# Phone and Messages as the default phone and SMS apps, Contacts and Photos as
# the system contacts and gallery apps, the Clock screen saver, and the Google
# WebView as the WebView implementation (overlay/a17).
PRODUCT_PACKAGES += \
    FrameworksResPixelExperienceGoogleApps
