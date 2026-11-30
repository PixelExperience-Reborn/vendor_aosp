/*
 * SPDX-FileCopyrightText: PixelExperience-Reborn
 * SPDX-License-Identifier: Apache-2.0
 */

package org.pixelexperience.setupwizard;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/**
 * Marks this package as the partner customization package of the setup wizard,
 * which looks it up by this receiver and reads its resources; nothing is sent to it.
 */
public class PartnerReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {}
}
