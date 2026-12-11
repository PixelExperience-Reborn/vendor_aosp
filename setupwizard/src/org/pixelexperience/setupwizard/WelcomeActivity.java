/*
 * SPDX-FileCopyrightText: PixelExperience-Reborn
 * SPDX-License-Identifier: Apache-2.0
 */

package org.pixelexperience.setupwizard;

import android.app.Activity;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemProperties;
import android.text.TextUtils;

import com.google.android.setupcompat.template.FooterBarMixin;
import com.google.android.setupcompat.template.FooterButton;
import com.google.android.setupdesign.GlifLayout;
import com.google.android.setupdesign.util.ThemeHelper;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * PixelExperience welcome screen, started by the setup wizard as its OEM pre-setup
 * step (com.android.setupwizard.OEM_PRE_SETUP). It follows the setup wizard theme
 * and its dynamic colors, and returns RESULT_OK to go on with the setup.
 */
public class WelcomeActivity extends Activity {
    // PixelExperience-Reborn-v<release>_<device>-<platform version>-<date>-<time>-<build type>
    private static final Pattern PLATFORM_VERSION = Pattern.compile("-(\\d+\\.\\d+)-");

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        // The theme the setup wizard passes in the intent, then its dynamic colors.
        ThemeHelper.applyTheme(this);
        ThemeHelper.trySetDynamicColor(this);
        super.onCreate(savedInstanceState);
        setContentView(R.layout.pe_setup_welcome);

        GlifLayout layout = findViewById(R.id.setup_wizard_layout);
        layout.setHeaderText(R.string.pe_setup_welcome_title);
        layout.setIcon(getDrawable(R.drawable.pe_setup_logo));
        layout.setDescriptionText(description());

        FooterBarMixin footer = layout.getMixin(FooterBarMixin.class);
        footer.setPrimaryButton(new FooterButton.Builder(this)
                .setText(R.string.pe_setup_next)
                .setListener(v -> next())
                .setButtonType(FooterButton.ButtonType.NEXT)
                .setTheme(com.google.android.setupdesign.R.style.SudGlifButton_Primary)
                .build());
    }

    private CharSequence description() {
        StringBuilder text = new StringBuilder(getString(R.string.pe_setup_welcome_text));
        Matcher m = PLATFORM_VERSION.matcher(
                SystemProperties.get("org.pixelexperience.version.display", ""));
        if (m.find()) {
            String version = m.group(1);
            String type = SystemProperties.get("org.pixelexperience.build_type", "");
            if (!TextUtils.isEmpty(type)) {
                version += " " + type;
            }
            text.append("\n\n").append(getString(R.string.pe_setup_welcome_version, version,
                    Build.VERSION.RELEASE_OR_PREVIEW_DISPLAY));
        }
        String maintainer = SystemProperties.get("org.pixelexperience.maintainer", "");
        if (!TextUtils.isEmpty(maintainer)) {
            text.append("\n").append(getString(R.string.pe_setup_welcome_maintainer, maintainer));
        }
        return text;
    }

    private void next() {
        setResult(RESULT_OK);
        finish();
    }

    @Override
    public void onBackPressed() {
        setResult(RESULT_CANCELED);
        super.onBackPressed();
    }
}
