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
import java.util.Collections;
import java.util.Deque;
import java.util.List;
import java.util.Locale;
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
 * <p>The settings screen ({@link TwVehicleModelsPreferenceFragment}) uses the same path: a
 * picked file is copied into {@code import/} ({@link #importFile}) or the folder is
 * scanned again ({@link #rescan}), and the file is queued like one found at start. While
 * the settings screen is shown, the dialog opens on it ({@link #setDialogHost}); when that
 * screen closes with the dialog open, the dialog is asked again on the map. Removing a
 * pack ({@link #removePack}) and the read-only check run on the same worker thread, so
 * they never overlap an install.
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

    /** Result of a settings action, delivered on the UI thread. */
    interface Done<T> {
        void done(T result, String error);
    }

    private final Context plugin;
    private final PackInstaller installer;
    private final Reregister reregister;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    // Worker thread only: packs waiting, and the one being checked or waiting for an answer
    private final Deque<File> queue = new ArrayDeque<>();
    private File current;
    private volatile boolean stopped;
    // UI thread only
    private AlertDialog dialog;
    private Context dialogContext;
    private Activity dialogHost;
    private Runnable onPacksChanged;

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
            enqueue(files);
        });
    }

    /**
     * Scan {@code import/} again and queue the packs that are not queued yet. Reports the
     * number of packs queued now.
     */
    void rescan(Done<Integer> done) {
        submit(() -> {
            int n = enqueue(installer.pendingImports());
            Log.i(TAG, "Rescan of " + installer.importDir() + ": " + n + " new pack(s)");
            post(done, n, null);
        });
    }

    /**
     * Copy a picked {@code .twvm} into {@code import/} (a file already in {@code import/}
     * is used as it is) and queue it. Reports the file in {@code import/}.
     */
    void importFile(File picked, Done<File> done) {
        submit(() -> {
            File f;
            try {
                File parent = picked.getAbsoluteFile().getParentFile();
                boolean inImport = parent != null && parent.getCanonicalPath()
                        .equals(installer.importDir().getCanonicalPath())
                        && picked.getName().toLowerCase(Locale.ROOT)
                                .endsWith(PackInstaller.EXTENSION);
                f = inImport ? picked : installer.copyToImport(picked);
            } catch (Exception e) {
                Log.w(TAG, "Cannot copy " + picked + " to " + installer.importDir(), e);
                post(done, null, e.getMessage() != null ? e.getMessage() : e.toString());
                return;
            }
            post(done, f, null);
            enqueue(Collections.singletonList(f));
        });
    }

    /** Uninstall a pack and register everything again (S9). */
    void removePack(String id, Done<Boolean> done) {
        submit(() -> {
            try {
                installer.removePack(id);
            } catch (PackInstaller.Rejected r) {
                Log.w(TAG, "Cannot remove pack " + id + ": " + r.getMessage());
                post(done, false, r.getMessage());
                return;
            }
            ui.post(() -> {
                if (!stopped)
                    reregister.run();
                if (done != null)
                    done.done(true, null);
            });
        });
    }

    /** Run read-only work (settings overview, check) on the worker thread. */
    void execute(Runnable r) {
        submit(r);
    }

    /**
     * Show confirmation dialogs on this Activity (ATAK's settings screen) while it is
     * shown; UI thread.
     */
    void setDialogHost(Activity host) {
        dialogHost = host;
    }

    /**
     * The settings screen is closing: new dialogs go to the map again, and an open dialog
     * on {@code host} is closed and asked again on the map; UI thread.
     */
    void releaseDialogHost(Activity host) {
        if (dialogHost == host)
            dialogHost = null;
        if (dialog != null && dialogContext == host) {
            try {
                dialog.dismiss();
            } catch (Exception ignored) {
            }
        }
    }

    /**
     * Run {@code r} on the UI thread after a pack was installed, rejected, failed or
     * cancelled, so the settings screen can list the installed packs again; null clears
     * it. UI thread.
     */
    void setOnPacksChanged(Runnable r) {
        onPacksChanged = r;
    }

    /** Clear the callback if it is still {@code r}; UI thread. */
    void clearOnPacksChanged(Runnable r) {
        if (onPacksChanged == r)
            onPacksChanged = null;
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

    /** Queue files that are not queued or in progress; returns how many were added. */
    private int enqueue(List<File> files) {
        int n = 0;
        for (File f : files) {
            if (f.equals(current) || queue.contains(f))
                continue;
            queue.add(f);
            n++;
        }
        if (current == null)
            next();
        return n;
    }

    private void next() {
        current = null;
        if (stopped)
            return;
        File f = queue.poll();
        if (f == null)
            return;
        current = f;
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
        // The reason stays in English, as written by PackVerifier / PackInstaller and in
        // the .reason.txt (same messages as tools/verify_pack.py); the template labels it
        notify(NotificationUtil.RED, text().getString(titleRes, name),
                text().getString(R.string.pack_notify_rejected_msg,
                        reasons.isEmpty() ? "?" : reasons.get(0)));
        ui.post(this::packsChanged);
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
            String msg = text().getString(R.string.pack_notify_installed_msg,
                    s.added.size(), s.updated.size(), s.overridden.size(),
                    s.removed.size());
            if (!s.overridden.isEmpty())
                msg += "\n" + text().getString(R.string.pack_notify_overridden,
                        names(s.overridden));
            notify(s.overridden.isEmpty() ? NotificationUtil.GREEN : NotificationUtil.YELLOW,
                    text().getString(R.string.pack_notify_installed_title, s.packId,
                            s.version),
                    msg);
            packsChanged();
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
                text().getString(R.string.pack_notify_cancelled_title,
                        staged.summary.packId),
                text().getString(R.string.pack_notify_cancelled_msg));
        ui.post(this::packsChanged);
        next();
    }

    // ---- UI thread ----------------------------------------------------------------------

    /** Show the summary once the map can host a dialog. */
    private void ask(PackInstaller.Staged staged, int attempt) {
        if (stopped) {
            installer.cancel(staged);
            return;
        }
        Context ctx = null;
        Activity host = dialogHost;
        if (host != null && !host.isFinishing() && host.getWindow() != null
                && host.getWindow().getDecorView().getWindowToken() != null) {
            ctx = host;
        } else {
            MapView mv = MapView.getMapView();
            Context c = mv != null ? mv.getContext() : null;
            if (c instanceof Activity && !((Activity) c).isFinishing()
                    && mv.getWindowToken() != null)
                ctx = c;
        }
        if (ctx != null) {
            try {
                dialogContext = ctx;
                dialog = PackConfirmDialog.show(ctx, text(), staged.summary,
                        () -> {
                            dialog = null;
                            dialogContext = null;
                            submit(() -> install(staged));
                        },
                        () -> {
                            dialog = null;
                            dialogContext = null;
                            submit(() -> cancel(staged));
                        },
                        () -> {
                            // Closed without an answer: ask again (on the map), or drop
                            // the staging copy when the plugin is stopping
                            dialog = null;
                            dialogContext = null;
                            if (stopped)
                                installer.cancel(staged);
                            else
                                ui.post(() -> ask(staged, 0));
                        });
                Log.i(TAG, "Asking to install model pack " + staged.summary.packId + "@"
                        + staged.summary.version);
                return;
            } catch (Exception e) {
                dialog = null;
                dialogContext = null;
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

    private <T> void post(Done<T> done, T result, String error) {
        if (done != null)
            ui.post(() -> done.done(result, error));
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

    /** The plugin context in the chosen UI language (read at every use). */
    private Context text() {
        return PluginLocale.localized(plugin);
    }

    /** The settings screen lists the installed packs again; UI thread. */
    private void packsChanged() {
        Runnable r = onPacksChanged;
        if (r == null)
            return;
        try {
            r.run();
        } catch (Exception e) {
            Log.w(TAG, "Settings refresh failed", e);
        }
    }

    private String names(Map<String, String> map) {
        Context c = text();
        String sep = c.getString(R.string.list_separator);
        List<String> keys = new ArrayList<>(map.keySet());
        if (keys.size() <= MAX_LISTED)
            return TextUtils.join(sep, keys);
        return TextUtils.join(sep, keys.subList(0, MAX_LISTED))
                + c.getString(R.string.pack_more, keys.size());
    }
}
