package __PACKAGE__;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;

/**
 * Keeps MadDrop alive while the screen is off so files can still arrive.
 *
 * Android suspends or kills an app that only has a window open, which is why
 * receiving used to stop the moment the app was backgrounded. A foreground
 * service with an ongoing notification keeps the process running. It asks for
 * no wake lock and does not touch the network itself: Qt keeps doing the work,
 * the service only stops Android from freezing it.
 *
 * `scripts/patch_android_project.py` copies this file into the generated Gradle
 * project and replaces the package line above with the app's own package.
 */
public class MadDropService extends Service {
    private static final String CHANNEL_ID = "maddrop-receiving";
    private static final int NOTIFICATION_ID = 47731;

    /** Start (or refresh) the service; safe to call from the Activity. */
    public static void start(Context context) {
        Intent intent = new Intent(context, MadDropService.class);
        try {
            if (Build.VERSION.SDK_INT >= 26) {
                context.startForegroundService(intent);
            } else {
                context.startService(intent);
            }
        } catch (RuntimeException ignored) {
            // Some phones refuse background starts outright. MadDrop still
            // receives files while its window is open, so this is not fatal.
        }
    }

    /** Stop the service so the notification goes away with the app. */
    public static void stop(Context context) {
        try {
            context.stopService(new Intent(context, MadDropService.class));
        } catch (RuntimeException ignored) {
        }
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        // START_STICKY: if the phone reclaims the process, bring it back.
        return START_STICKY;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        showNotification();
    }

    @Override
    public void onDestroy() {
        if (Build.VERSION.SDK_INT >= 24) {
            stopForeground(STOP_FOREGROUND_REMOVE);
        } else {
            stopForeground(true);
        }
        super.onDestroy();
    }

    private void showNotification() {
        NotificationManager manager =
                (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= 26 && manager != null) {
            NotificationChannel channel = new NotificationChannel(
                    CHANNEL_ID, "Ready to receive", NotificationManager.IMPORTANCE_LOW);
            channel.setDescription("Shown while MadDrop can receive files.");
            channel.setShowBadge(false);
            manager.createNotificationChannel(channel);
        }

        Notification.Builder builder = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(this, CHANNEL_ID)
                : new Notification.Builder(this);
        Notification notification = builder
                .setContentTitle("MadDrop is ready")
                .setContentText("Waiting for files on this network")
                .setSmallIcon(android.R.drawable.stat_sys_download)
                .setOngoing(true)
                .setPriority(Notification.PRIORITY_LOW)
                .build();

        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(NOTIFICATION_ID, notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        } else {
            startForeground(NOTIFICATION_ID, notification);
        }
    }
}
