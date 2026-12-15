# Branding
$(call inherit-product, vendor/aosp/config/branding.mk)

PRODUCT_BRAND ?= PixelExperience

# Android 17 owns ART, date/locale defaults and property placement.
# Keep PE's historically intentional roaming default, but never export old
# Dalvik debug knobs or a globally forced US date format.
PRODUCT_SYSTEM_PROPERTIES += \
    ro.com.android.dataroaming=false

# Google client identification is product-scoped, and only included for
# independently licensed GMS builds. Do not duplicate the same key in system
# and product or assume proprietary Google apps are available.
ifeq ($(WITH_GMS),true)
PRODUCT_PRODUCT_PROPERTIES += \
    ro.com.google.clientidbase=$(if $(strip $(PRODUCT_GMS_CLIENTID_BASE)),$(strip $(PRODUCT_GMS_CLIENTID_BASE)),android-google)
endif

# Android 17 owns ADB authorization and USB defaults by build variant.
# Do not override ro.adb.secure or persist.sys.usb.config from the PE product.
# Preserve AOSP17 Rescue Party and StrictMode behavior.

# Keep historical Lineage Health support for later HAL/permission review.
# It is NOT a core dependency of the independent PE-Reborn platform.
ifeq ($(PE_A17_PORT_LINEAGE_HEALTH_PERMISSIONS),true)
PRODUCT_COPY_FILES += \
    vendor/aosp/config/permissions/privapp-permissions-lineagehw.xml:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/permissions/privapp-permissions-lineagehw.xml \
    vendor/aosp/config/permissions/org.lineageos.health.xml:$(TARGET_COPY_OUT_PRODUCT)/etc/permissions/org.lineageos.health.xml
endif

# Old PE updater is not part of the AOSP17 base graph. The directory and
# module may be packaged only after a reviewed PE OTA implementation is chosen.
ifeq ($(PE_A17_PORT_UPDATER),true)
ifneq ($(filter OFFICIAL CI,$(CUSTOM_BUILD_TYPE)),)
$(call inherit-product, vendor/aosp/config/ota.mk)
PRODUCT_COPY_FILES += \
    vendor/aosp/prebuilt/common/etc/init/init.pixelexperience-updater.rc:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/init/init.pixelexperience-updater.rc
endif
endif

# Enable SIP+VoIP on all targets
PRODUCT_COPY_FILES += \
    frameworks/native/data/etc/android.software.sip.voip.xml:system/etc/permissions/android.software.sip.voip.xml

# Enable wireless Xbox 360 controller support
PRODUCT_COPY_FILES += \
    frameworks/base/data/keyboards/Vendor_045e_Product_028e.kl:$(TARGET_COPY_OUT_PRODUCT)/usr/keylayout/Vendor_045e_Product_0719.kl

# Enforce privapp-permissions whitelist
PRODUCT_SYSTEM_PROPERTIES += \
    ro.control_privapp_permissions=enforce

# Power whitelist
PRODUCT_COPY_FILES += \
    vendor/aosp/config/permissions/custom-power-whitelist.xml:system/etc/sysconfig/custom-power-whitelist.xml

# Do not include art debug targets
PRODUCT_ART_TARGET_INCLUDE_DEBUG_BUILD := false

# Strip the local variable table and the local variable type table to reduce
# the size of the system image. This has no bearing on stack traces, but will
# leave less information available via JDWP.
PRODUCT_MINIMIZE_JAVA_DEBUG_INFO := true

# Android17 supplies its own charger resources. The original PE charger
# animation and packaging remain available, but only after device/partition
# validation confirms they are still appropriate.
ifeq ($(PE_A17_PORT_LEGACY_CHARGER),true)
PRODUCT_PACKAGES += \
    charger_res_images \
    product_charger_res_images \
    product_charger_res_images_vendor
endif

# Keep AOSP17's ext4 tooling. The old NTFS user-space module names and
# fsck/mount semantics need a modern source/module ownership check.
PRODUCT_PACKAGES += \
    mke2fs
ifeq ($(PE_A17_PORT_NTFS),true)
PRODUCT_PACKAGES += \
    fsck.ntfs \
    mkfs.ntfs \
    mount.ntfs
endif

# Storage manager
PRODUCT_SYSTEM_PROPERTIES += \
    ro.storage_manager.enabled=true

# Media
PRODUCT_SYSTEM_PROPERTIES += \
    media.recorder.show_manufacturer_and_model=true

# Static PE overlays must be reviewed for Android17 resource contracts.
ifeq ($(PE_A17_PORT_LEGACY_OVERLAYS),true)
PRODUCT_ENFORCE_RRO_EXCLUDED_OVERLAYS += \
    vendor/aosp/overlay

PRODUCT_PACKAGE_OVERLAYS += \
    vendor/aosp/overlay/common
endif

# The reviewed Android 17 successors of overlay/common (overlay/a17): runtime
# resource overlays with only the resources Android 17 still defines
# (tests/a17_overlays_test.py). Doze and app standby need a cloud messaging
# service, so they are on in the GApps edition only, like the Google app in the
# hotseat search bar of Launcher3 (it overrides AOSP QuickSearchBox) and Markup
# as the editor of screenshots (MindTheGapps). SystemUIResPixelExperience
# makes the lock screen shortcuts choosable, flashlight and camera by default.
PRODUCT_PACKAGES += \
    FrameworksResPixelExperience \
    SettingsProviderResPixelExperience \
    SystemUIResPixelExperience
ifeq ($(WITH_GMS),true)
PRODUCT_PACKAGES += \
    FrameworksResPixelExperienceGms \
    Launcher3ResPixelExperienceGms \
    SystemUIResPixelExperienceGms
endif

# The AOSP WebView with its Google Play services client library told that it runs
# inside other apps, so the app that shows a web page no longer crashes on barcode
# detection, WebOTP or WebAuthn. webview_pe overrides webview
# (vendor/aosp/webview/Android.bp).
PRODUCT_PACKAGES += \
    webview_pe

# Gesture navigation by default, as on Pixel (the setup wizard used to end with
# three buttons)
# The default mode is config_navBarInteractionMode, 0 in framework-res, but each mode
# overlay also sets the navigation bar height, the gesture area and the booleans of its
# mode, so the base value is left alone: OverlayManagerService enables the overlay named
# in ro.boot.vendor.overlay.theme for a user only while its category
# (com.android.internal.navigation_bar_mode) has no enabled overlay, so a new install or
# a factory reset starts with gestures and a mode chosen in Settings is kept
# (tests/a17_navigation_mode_test.py)
# Checked on mondrian with the 20261203 build: OverlayManager logged "Enabling default
# overlay" for the gestural one at boot and navigation_mode became 2
# Not an init script: init refuses exec_background of /system/bin/sh without a domain
# transition, even in permissive mode, so the script never ran
# Not an OverlayConfig of /product either: with a config.xml in the partition
# OverlayConfig ignores android:isStatic, so every static overlay of /product
# (PixelExperience, MindTheGapps) would stay disabled, and a configured overlay that is
# missing in an edition stops zygote at boot
PRODUCT_PACKAGES += \
    NavigationBarModeGesturalOverlay \
    NavigationBarMode3ButtonOverlay
PRODUCT_PRODUCT_PROPERTIES += \
    ro.boot.vendor.overlay.theme=com.android.internal.systemui.navbar.gestural

# Legacy TouchGestures requires a reviewed Android17 framework/service port.
# Retain the historical package selection only as an explicit port candidate.
ifeq ($(PE_A17_PORT_TOUCH_GESTURES),true)
PRODUCT_PACKAGES += \
    TouchGestures
endif

# Voice recorder of LineageOS (packages/apps/Recorder, pinned in the build manifest):
# a normal product app with plain AOSP APIs. Installed when the project is in the tree.
ifneq ($(wildcard packages/apps/Recorder/app/Android.bp),)
PRODUCT_PACKAGES += \
    Recorder
endif

# One Handed mode
PRODUCT_PRODUCT_PROPERTIES += \
    ro.support_one_handed_mode?=true \

# Use the Android 17 AOSP HOME/Quickstep module for the independent PE
# product. Its Android.bp lives in platform/packages/apps/Launcher3 and
# declares privileged system_ext placement, HOME overrides and the required
# launcher permission/protolog modules. The historical PE Launcher3 fork is
# Android 8.1 and is NOT a replacement for the official Android 17 module.
# Selecting it here is separate from an eventual product build/runtime test.
# Always provide an open-source HOME baseline; WITH_GMS does not guarantee
# that a verified, licensed Pixel Launcher is present in the source graph.
# When a real Google launcher product is qualified, its HOME/Quickstep and
# privileged-app packaging must be reconciled explicitly before release.
PRODUCT_PACKAGES += \
    Launcher3QuickStep

# Wallpaper & style (AOSP ThemePicker) as on Pixel: wallpaper colors and the
# Monet color choices, themed icons, icon shape, app grid and dark theme. It
# is a system_ext privileged app; its privileged permissions are listed in
# privapp-permissions-com.android.wallpaper.xml (enforced privapp allowlist).
# ThemePickerResPixelExperience (overlay/a17) lets it find the themed icons of
# the AOSP launcher, which only Pixel Launcher declared the way it looks for.
# ThemesStub (packages/apps/ThemePicker/themes, com.android.customization.themes)
# holds the preset colors of the "Other colors" tab: Monochromatic (black and
# white) and seven Rainbow colors. ThemePicker reads them from that package
# only (ColorProvider); without it the tab stays empty.
# Launcher3ResPixelExperience makes "Wallpaper & style" of the home screen menu
# open it without asking which app to use, as Pixel Launcher does.
# SettingsResPixelExperience does the same for Settings: its top level entry
# and the lock screen shortcuts entry, which opens the Shortcuts of ThemePicker.
PRODUCT_PACKAGES += \
    ThemePicker \
    ThemePickerResPixelExperience \
    ThemesStub \
    SettingsResPixelExperience \
    Launcher3ResPixelExperience
PRODUCT_COPY_FILES += \
    vendor/aosp/config/permissions/privapp-permissions-com.android.wallpaper.xml:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/permissions/privapp-permissions-com.android.wallpaper.xml

# The system UI, the home screen and Settings are compiled ahead of time in
# full. Without a profile they would be preopted with "verify" only and run
# interpreted and JIT compiled until ART recompiles them during idle
# maintenance, which stutters scrolling and app launches of a fresh install.
PRODUCT_DEXPREOPT_SPEED_APPS += \
    SystemUI \
    Launcher3QuickStep \
    Settings

# GMS alone does not supply audited SystemUIGoogle/NexusLauncherRelease
# modules. Never request preopt of absent or unreviewed privileged Google apps.
ifeq ($(WITH_GMS),true)
ifeq ($(PE_A17_PORT_GOOGLE_PRIV_APPS),true)
PRODUCT_DEXPREOPT_SPEED_APPS += \
    SystemUIGoogle \
    NexusLauncherRelease
endif
endif

# ART on Android17 owns SystemUI compiler filters via its release config.
# Do not force the historical Dalvik setting from PE's common product.

# SystemUI plugins
PRODUCT_PACKAGES += \
    QuickAccessWallet

# Google keyboard and SetupWizard settings only when GMS is enabled.
ifeq ($(WITH_GMS),true)
# The greeting of the Google setup wizard says PixelExperience.
PRODUCT_PACKAGES += \
    PixelExperienceWelcomeOverlay

# Google Carrier Services (carrierservices/): RCS and the carrier services of Google
# Messages and of the sign-in with the phone number. Not in the Pixel OTA, so the
# APK that Google Play delivers is kept in carrierservices/.
PRODUCT_PACKAGES += \
    GoogleCarrierServices

# Contacts permissions of Google Play services and the contacts sync adapter;
# without them the Google contacts sync fails and Contacts stays empty.
PRODUCT_COPY_FILES += \
    vendor/aosp/config/default-permissions/default-permissions-pe-gms.xml:$(TARGET_COPY_OUT_PRODUCT)/etc/default-permissions/default-permissions-pe-gms.xml

# Gboard configuration
PRODUCT_PRODUCT_PROPERTIES += \
    ro.com.google.ime.theme_id=5

# Gboard as the system keyboard, as on Pixel. Reproduced from the official
# Pixel OTA pinned in vendor/aosp/gboard/gboard-source.json by
# vendor/aosp/gboard/extract_gboard.py: the build script runs it before lunch
# and stops when it fails. The module exists only once the APK is extracted;
# it overrides the AOSP LatinIME. Gboard downloads its language models itself.
ifneq ($(wildcard vendor/aosp/gboard/proprietary/LatinIMEGooglePrebuilt.apk),)
PRODUCT_PACKAGES += \
    LatinIMEGooglePrebuilt
endif

# SetupWizard configuration
PRODUCT_PRODUCT_PROPERTIES += \
    ro.setupwizard.enterprise_mode=1 \
    ro.setupwizard.rotation_locked=true \
    setupwizard.enable_assist_gesture_training=true \
    setupwizard.theme=glif_expressive \
    setupwizard.feature.baseline_setupwizard_enabled=true \
    setupwizard.feature.skip_button_use_mobile_data.carrier1839=true \
    setupwizard.feature.show_pai_screen_in_main_flow.carrier1839=false \
    setupwizard.feature.show_pixel_tos=false

# Setup wizard as on Pixel: Material 3 Expressive theme that follows the dark
# theme (glif_expressive), the wallpaper (Monet) colors through the partner
# package and the PixelExperience welcome screen (vendor/aosp/setupwizard).
PRODUCT_PACKAGES += \
    PixelExperienceSetupWizard
endif

# StorageManager configuration
PRODUCT_PRODUCT_PROPERTIES += \
    ro.storage_manager.show_opt_in=false

# Google-specific product metadata only when GMS is enabled.
ifeq ($(WITH_GMS),true)
# OPA configuration
PRODUCT_PRODUCT_PROPERTIES += \
    ro.opa.eligible_device=true

# Google legal
PRODUCT_PRODUCT_PROPERTIES += \
    ro.url.legal=http://www.google.com/intl/%s/mobile/android/basic/phone-legal.html \
    ro.url.legal.android_privacy=http://www.google.com/intl/%s/mobile/android/basic/privacy.html

# Google Play services configuration
PRODUCT_PRODUCT_PROPERTIES += \
    ro.error.receiver.system.apps=com.google.android.gms \
    ro.atrace.core.services=com.google.android.gms,com.google.android.gms.ui,com.google.android.gms.persistent
endif

# Text classification is provided through AOSP17's updatable ExtServices
# and its versioned model sources. Old standalone model modules are not
# guaranteed to exist in the Mainline-era Soong graph.
ifeq ($(PE_A17_PORT_LEGACY_TEXTCLASSIFIER),true)
PRODUCT_PACKAGES += \
    libtextclassifier_annotator_en_model \
    libtextclassifier_annotator_universal_model \
    libtextclassifier_actions_suggestions_universal_model \
    libtextclassifier_lang_id_model
endif

# Keep legacy Qualcomm vendorcompat libraries device-scoped. The base
# cannot assume Android14 vendor blob ABI or old protobuf modules.
ifeq ($(PE_A17_PORT_QCOM_VENDORCOMPAT),true)
PRODUCT_PACKAGES += \
    libprotobuf-cpp-full-3.9.1-vendorcompat \
    libprotobuf-cpp-lite-3.9.1-vendorcompat
endif

# Camera2 remains the official Android17 default. Port Aperture as an
# optional PE feature only after its CameraX/Soong and runtime validation.
ifeq ($(PE_A17_PORT_APERTURE),true)
ifneq ($(PRODUCT_NO_CAMERA),true)
PRODUCT_PACKAGES += \
    Aperture
endif
endif

# AOSP17 navigation mode: gestures by default through ro.boot.vendor.overlay.theme,
# see the navigation block above

# Pixel customization
TARGET_SUPPORTS_GOOGLE_RECORDER ?= true
TARGET_INCLUDE_STOCK_ARCORE ?= true
TARGET_INCLUDE_LIVE_WALLPAPERS ?= true
TARGET_SUPPORTS_QUICK_TAP ?= false
TARGET_SUPPORTS_CALL_RECORDING ?= true

# The old FaceUnlockService is privileged and unported on AOSP17. Never
# advertise face hardware or package the service from a generic product
# without a separately reviewed implementation and a real HAL.
TARGET_FACE_UNLOCK_SUPPORTED ?= false
ifeq ($(PE_A17_PORT_FACE_UNLOCK),true)
ifeq ($(TARGET_FACE_UNLOCK_SUPPORTED),true)
PRODUCT_PACKAGES += \
    FaceUnlockService
PRODUCT_SYSTEM_PROPERTIES += \
    ro.face_unlock_service.enabled=$(TARGET_FACE_UNLOCK_SUPPORTED)
PRODUCT_COPY_FILES += \
    frameworks/native/data/etc/android.hardware.biometrics.face.xml:$(TARGET_COPY_OUT_SYSTEM)/etc/permissions/android.hardware.biometrics.face.xml
endif
endif

# Keep the former Google launcher overlay as an optional PE migration item.
ifeq ($(PE_A17_PORT_LEGACY_OVERLAYS),true)
PRODUCT_PACKAGES += \
    NexusLauncherResOverlay
endif

# Audio
$(call inherit-product, vendor/aosp/config/audio.mk)

# Bootanimation
$(call inherit-product, vendor/aosp/config/bootanimation.mk)

# Fonts
$(call inherit-product, vendor/aosp/config/fonts.mk)

# Google apps: MindTheGapps for Android 17 (vendor/gapps, branch
# cinnamonbun, pinned in the manifest). A product ships them with
# WITH_GMS := true; the arch defaults to arm64.
ifeq ($(WITH_GMS),true)
TARGET_GAPPS_ARCH ?= arm64
ifeq ($(wildcard vendor/gapps/$(TARGET_GAPPS_ARCH)/$(TARGET_GAPPS_ARCH)-vendor.mk),)
$(error PixelExperience: WITH_GMS=true needs MindTheGapps in vendor/gapps)
endif
$(call inherit-product, vendor/gapps/$(TARGET_GAPPS_ARCH)/$(TARGET_GAPPS_ARCH)-vendor.mk)
# Shown in the build information (lunch and the build server banners).
CUSTOM_GAPPS := MindTheGapps
# The Google apps instead of the AOSP ones, as on Pixel: Phone, Messages,
# Contacts, Calendar, Clock, Photos and Chrome (googleapps/googleapps.mk); the
# WebView stays the AOSP one. Reproduced from the official Pixel OTA pinned in
# vendor/aosp/googleapps/google-apps-source.json by
# vendor/aosp/googleapps/extract_google_apps.py: the build script runs it
# before lunch and stops when it fails. Their modules exist only once it has
# verified every file, and the apps, their permissions and their framework
# defaults come together or not at all.
ifneq ($(wildcard vendor/aosp/googleapps/proprietary/Android.bp),)
$(call inherit-product, vendor/aosp/googleapps/googleapps.mk)
endif
endif

# OTA module and init are paired above and only selected when the reviewed
# AOSP17-compatible PE updater is actually available.

# The old Pixel RRO group targets old system/Google packages. Preserve its
# inventory, but require an explicit target-by-target AOSP17 port decision.
ifeq ($(PE_A17_PORT_LEGACY_OVERLAYS),true)
$(call inherit-product, vendor/aosp/config/rro_overlays.mk)
endif

# The historical vendor/pixel-framework config.mk overrides AOSP SystemUI
# and Settings with platform-signed APKs. Do not auto-include it in AOSP17.
# Its source/ABI/license/security review is tracked separately.

-include $(WORKSPACE)/build_env/image-auto-bits.mk
