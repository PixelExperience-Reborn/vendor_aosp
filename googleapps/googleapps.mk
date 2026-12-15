# SPDX-FileCopyrightText: PixelExperience-Reborn
# SPDX-License-Identifier: Apache-2.0
#
# Google apps of the GApps edition, as on Pixel: Phone, Messages, Contacts,
# Calendar, Clock, Photos and Chrome. Each one overrides the AOSP app it
# replaces, so these are not installed: Dialer, messaging, Contacts, Calendar,
# DeskClock, Gallery2 and Browser2 (WebView Browser Tester).
#
# The WebView is the AOSP one (the webview of external/chromium-webview,
# installed as webview_pe: vendor/aosp/webview), not the Google WebView of the
# Pixel OTA: that build has native libraries for arm64-v8a only, and since
# Android 15 the package manager does not install a
# multiArch app without libraries for every ABI the device runs natively
# (arm64-v8a and armeabi-v7a here), which left the device without a WebView.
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
    TrichromeLibrary-Stub

# Chrome and its Trichrome library: the stub APKs above
# and the compressed APKs next to them, which the package manager decompresses
# to /data on the first boot (product/app/<name>/<name>.apk.gz next to
# product/app/<name>-Stub), as on Pixel.
PRODUCT_COPY_FILES += \
    vendor/aosp/googleapps/proprietary/Chrome/Chrome.apk.gz:$(TARGET_COPY_OUT_PRODUCT)/app/Chrome/Chrome.apk.gz \
    vendor/aosp/googleapps/proprietary/TrichromeLibrary/TrichromeLibrary.apk.gz:$(TARGET_COPY_OUT_PRODUCT)/app/TrichromeLibrary/TrichromeLibrary.apk.gz

# Privileged permissions of Phone, Messages and Clock, and the apps that are
# not "stopped" on the first boot, as on Pixel.
PRODUCT_PACKAGES += \
    privapp-permissions-google-apps.xml \
    initial-package-stopped-states-google-apps.xml

# Phone and Messages as the default phone and SMS apps, Contacts and Photos as
# the system contacts and gallery apps and the Clock screen saver, and images
# and videos opened in Files go to Photos (overlay/a17).
PRODUCT_PACKAGES += \
    FrameworksResPixelExperienceGoogleApps \
    DocumentsUIResPixelExperienceGoogleApps
