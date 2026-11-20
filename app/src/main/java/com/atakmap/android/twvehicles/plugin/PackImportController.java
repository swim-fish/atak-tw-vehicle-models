package com.atakmap.android.twvehicles.plugin;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;

import com.atakmap.android.maps.MapView;
import com.atakmap.android.util.ATAKConstants;
import com.atakmap.android.util.NotificationUtil;
import com.atakmap.coremap.log.Log;

import java.io.File;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/**
 * Offers the packs in {@code atak/tools/tw_vehicle_models/import/} for installation, one
 * at a time (stage 1, folder drop).
 *
 * <p>For each {@code *.twvm}, in name order: {@link PackInstaller#preparePack} on a worker
 * thread. A rejected pack is moved to {@code import/rejected/} with a
 * {@code <file>.reason.txt} and a notification. A valid pack is shown in
 * {@link PackConfirmDialog} on the UI thread; when the map is not ready yet (no MapView,
 * or its Activity not attached), the dialog is retried every second. 安裝 commits the
 * pack, deletes the file from {@code import/}, registers all sources again and posts a
 * notification. 取消 deletes the staging copy and moves the file to
 * {@code import/cancelled/}, so it is not offered again at every start; move it back to
 * {@code import/} to be asked again. A pack whose dialog was never answered (ATAK or the
 * plugin stopped) stays in {@code import/} and is offered at the next start.
 *
 * <p>Packs are processed strictly one after another, because each install changes the
 * version check and the summary of the next pack.
 *
 * <p>The S5 import resolver is meant to reuse this path: {@code beginImport()} calls
 * {@link PackInstaller#preparePack} and returns, then the same dialog, commit and
 * notifications run, except that the resolver never moves or deletes its source file.
 */
final class PackImportController {

    private static final String TAG = TwVehicleModelsPlugin.TAG;
    private static final long RETRY_MS = 1000;
    private static final int MAX_LISTED = 5;

    /** Registers all sources again; runs on the UI thread. */
    interface Reregister {
        void run();
    }

    private final Context plugin;
    private final PackInstaller installer;
    private final Reregister reregister;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Deque<File> queue = new ArrayDeque<>();
    private volatile boolean stopped;
    private AlertDialog dialog;

    PackImportController(Context plugin, PackInstaller installer, Reregister reregister) {
        this.plugin = plugin;
        this.installer = installer;
        this.reregister = reregister;
    }

    /** Scan {@code import/} and offer every pack found. */
    void start() {
        worker.execute(() -> {
            List<File> files = installer.pendingImports();
            if (!files.isEmpty())
                Log.i(TAG, "Found " + files.size() + " model pack(s) in "
                        + installer.importDir());
            queue.addAll(files);
            next();
        });
    }

    /** Stop offering packs; an open dialog is dismissed without an answer. */
    void stop() {
        stopped = true;
        ui.removeCallbacksAndMessages(null);
        if (dialog != null) {
            try {
                dialog.dismiss();
            } catch (Exception ignored) {
            }
            dialog = null;
        }
        worker.shutdown();
        try {
            if (!worker.awaitTermination(3, TimeUnit.SECONDS))
                Log.w(TAG, "Model pack worker still busy at stop");
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    // ---- worker thread ------------------------------------------------------------------

    private void next() {
        if (stopped)
            return;
        File f = queue.poll();
        if (f == null)
            return;
        PackInstaller.Staged staged;
        try {
            staged = installer.preparePack(f);
        } catch (PackInstaller.Rejected r) {
            reject(f, f.getName(), r.reasons, R.string.pack_notify_rejected_title);
            next();
            return;
        }
        ui.post(() -> ask(staged, 0));
    }

    private void reject(File f, String name, List<String> reasons, int titleRes) {
        Log.w(TAG, "Rejected model pack " + f + ": " + TextUtils.join("; ", reasons));
        File moved = installer.moveToRejected(f, reasons);
        Log.i(TAG, "Moved " + f.getName() + " to " + moved);
        notify(NotificationUtil.RED, plugin.getString(titleRes, name),
                plugin.getString(R.string.pack_notify_rejected_msg,
                        reasons.isEmpty() ? "?" : reasons.get(0)));
    }

    private void install(PackInstaller.Staged staged) {
        PackInstaller.Summary s = staged.summary;
        try {
            installer.commitPack(staged);
        } catch (PackInstaller.Rejected r) {
            reject(staged.source, staged.source.getName(), r.reasons,
                    R.string.pack_notify_failed_title);
            next();
            return;
        }
        installer.deleteImported(staged.source);
        ui.post(() -> {
            if (stopped)
                return;
            reregister.run();
            String msg = plugin.getString(R.string.pack_notify_installed_msg,
                    s.added.size(), s.updated.size(), s.overridden.size(),
                    s.removed.size());
            if (!s.overridden.isEmpty())
                msg += "\n" + plugin.getString(R.string.pack_notify_overridden,
                        names(s.overridden));
            notify(s.overridden.isEmpty() ? NotificationUtil.GREEN : NotificationUtil.YELLOW,
                    plugin.getString(R.string.pack_notify_installed_title, s.packId,
                            s.version),
                    msg);
        });
        next();
    }

    private void cancel(PackInstaller.Staged staged) {
        installer.cancel(staged);
        File moved = installer.moveToCancelled(staged.source);
        Log.i(TAG, "Cancelled model pack " + staged.summary.packId + "@"
                + staged.summary.version + "; moved " + staged.source.getName() + " to "
                + moved);
        notify(NotificationUtil.WHITE,
                plugin.getString(R.string.pack_notify_cancelled_title,
                        staged.summary.packId),
                plugin.getString(R.string.pack_notify_cancelled_msg));
        next();
    }

    // ---- UI thread ----------------------------------------------------------------------

    /** Show the summary once the map can host a dialog. */
    private void ask(PackInstaller.Staged staged, int attempt) {
        if (stopped) {
            installer.cancel(staged);
            return;
        }
        MapView mv = MapView.getMapView();
        Context ctx = mv != null ? mv.getContext() : null;
        boolean ready = ctx instanceof Activity && !((Activity) ctx).isFinishing()
                && mv.getWindowToken() != null;
        if (ready) {
            try {
                dialog = PackConfirmDialog.show(ctx, plugin, staged.summary,
                        () -> {
                            dialog = null;
                            submit(() -> install(staged));
                        },
                        () -> {
                            dialog = null;
                            submit(() -> cancel(staged));
                        });
                Log.i(TAG, "Asking to install model pack " + staged.summary.packId + "@"
                        + staged.summary.version);
                return;
            } catch (Exception e) {
                Log.w(TAG, "Cannot show the model pack dialog yet", e);
            }
        }
        if (attempt == 0)
            Log.i(TAG, "Map not ready; model pack dialog deferred");
        ui.postDelayed(() -> ask(staged, attempt + 1), RETRY_MS);
    }

    // ---- helpers ------------------------------------------------------------------------

    private void submit(Runnable r) {
        try {
            worker.execute(r);
        } catch (java.util.concurrent.RejectedExecutionException e) {
            Log.w(TAG, "Plugin stopping; model pack answer dropped");
        }
    }

    private void notify(NotificationUtil.NotificationColor color, String title, String msg) {
        ui.post(() -> {
            try {
                NotificationUtil.getInstance().postNotification(ATAKConstants.getIconId(),
                        color, title, title, msg);
            } catch (Exception e) {
                Log.w(TAG, "Notification failed: " + title + ": " + msg, e);
            }
        });
    }

    private String names(Map<String, String> map) {
        List<String> keys = new ArrayList<>(map.keySet());
        if (keys.size() <= MAX_LISTED)
            return TextUtils.join("、", keys);
        return TextUtils.join("、", keys.subList(0, MAX_LISTED))
                + plugin.getString(R.string.pack_more, keys.size());
    }
}
