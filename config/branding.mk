# PixelExperience naming metadata. Android platform version and patch level
# are controlled separately by the pinned AOSP 17 platform/build/release sources.
# Device codename, as PixelExperience names its builds: the product
# aosp_<device> builds <device> (PE 14 exported it from build/envsetup.sh).
CUSTOM_BUILD ?= $(patsubst aosp_%,%,$(TARGET_PRODUCT))

# OFFICIAL for the builds of the PixelExperience-Reborn build server (its
# build script sets it), UNOFFICIAL for everyone else.
CUSTOM_BUILD_TYPE ?= UNOFFICIAL

# One UTC epoch feeds both labels, optionally fixed by the build environment.
# An official/reproducible release should provide SOURCE_DATE_EPOCH explicitly.
CUSTOM_BUILD_DATE_UTC := $(if $(strip $(SOURCE_DATE_EPOCH)),$(strip $(SOURCE_DATE_EPOCH)),$(shell date -u +%s))
CUSTOM_BUILD_DATE := $(shell date -u -d "@$(CUSTOM_BUILD_DATE_UTC)" +%Y%m%d-%H%M)

# ROM labeling only; never override AOSP PLATFORM_VERSION or SDK values.
CUSTOM_PLATFORM_VERSION := 17.0
CUSTOM_VERSION_PROP := seventeen

# Release of PixelExperience Reborn, as 1.0, 1.1 or 1.0.1: in the name of the
# build and its package, and next to the build type on the Android version
# screen (Settings, PeFirmwareHeader). The build server takes it from the
# version input of each build; other builds are the release below. Digits and
# dots only: it is a system property value and a part of a file name.
CUSTOM_RELEASE_VERSION ?= 1.0
ifneq ($(words $(CUSTOM_RELEASE_VERSION)),1)
$(error CUSTOM_RELEASE_VERSION must be a release as 1.0, not '$(CUSTOM_RELEASE_VERSION)')
endif
ifneq ($(subst 0,,$(subst 1,,$(subst 2,,$(subst 3,,$(subst 4,,$(subst 5,,$(subst 6,,$(subst 7,,$(subst 8,,$(subst 9,,$(subst .,,$(CUSTOM_RELEASE_VERSION)))))))))))),)
$(error CUSTOM_RELEASE_VERSION must be a release as 1.0, not '$(CUSTOM_RELEASE_VERSION)')
endif

# Name of the build and of its package (bacon):
# PixelExperience-Reborn-v<release>_<device>-<platform version>-<date>-<time>-<build type>
# The release follows a "v" and the device an "_", so the platform version is
# still the first "-<digits>.<digits>-" of the name (Settings, setup wizard).
CUSTOM_VERSION := PixelExperience-Reborn-v$(CUSTOM_RELEASE_VERSION)_$(CUSTOM_BUILD)-$(CUSTOM_PLATFORM_VERSION)-$(CUSTOM_BUILD_DATE)-$(CUSTOM_BUILD_TYPE)

# Product inheritance is the supported place for PE-specific system properties.
# No fingerprint, signing-tag or ro.build.version.security_patch overrides.
PRODUCT_SYSTEM_PROPERTIES += \
    org.pixelexperience.version=$(CUSTOM_VERSION_PROP) \
    org.pixelexperience.version.display=$(CUSTOM_VERSION) \
    org.pixelexperience.version.release=$(CUSTOM_RELEASE_VERSION) \
    org.pixelexperience.build_date=$(CUSTOM_BUILD_DATE) \
    org.pixelexperience.build_date_utc=$(CUSTOM_BUILD_DATE_UTC) \
    org.pixelexperience.build_type=$(CUSTOM_BUILD_TYPE)

# The PixelExperience-Reborn team on the Android version screen (Settings,
# PeFirmwareHeader): name|role|link. The role is founder, developer,
# maintainer or tester, shown in English; the card opens the link.
PRODUCT_SYSTEM_PROPERTIES += \
    org.pixelexperience.team.0=LF5|founder|https://github.com/LF52406 \
    org.pixelexperience.team.1=Nanairo|developer|https://github.com/nanairo8890

# Maintainer of the device (its product makefile sets CUSTOM_MAINTAINER).
ifneq ($(strip $(CUSTOM_MAINTAINER)),)
PRODUCT_SYSTEM_PROPERTIES += org.pixelexperience.maintainer=$(CUSTOM_MAINTAINER)
endif

# AOSP supplies its platform security patch from release config. Never publish
# a fabricated (or device/vendor) patch date. Only mirror a known platform value.
ifneq ($(strip $(PLATFORM_SECURITY_PATCH)),)
PRODUCT_SYSTEM_PROPERTIES += org.pixelexperience.build_security_patch=$(PLATFORM_SECURITY_PATCH)
endif
