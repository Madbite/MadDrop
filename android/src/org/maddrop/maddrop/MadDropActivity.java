package org.maddrop.maddrop;

import android.os.Build;
import android.os.Bundle;

import org.qtproject.qt.android.bindings.QtActivity;

/**
 * The window Qt starts, with one addition: bring up the receive service.
 *
 * `buildozer.spec`'s `android.entrypoint` points here instead of at QtActivity,
 * so the service starts as the window opens. The service is never stopped from
 * here: Android destroys this Activity on rotation or memory pressure, and a
 * stop would end background receiving for the rest of the session.
 */
public class MadDropActivity extends QtActivity {
    private static final int NOTIFICATION_REQUEST = 47731;

    @Override
    public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        MadDropService.start(this);
        if (Build.VERSION.SDK_INT >= 33) {
            requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"},
                    NOTIFICATION_REQUEST);
        }
    }
}
