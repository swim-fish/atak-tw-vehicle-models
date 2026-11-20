package com.atakmap.android.twvehicles.plugin;

import com.atakmap.coremap.filesystem.FileSystemUtils;
import com.atakmap.coremap.io.IOProviderFactory;
import com.atakmap.coremap.log.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * Installs model packs ({@code .twvm}) into {@code atak/tools/tw_vehicle_models/packs/}.
 *
 * <p>Installation is split in two so that the user confirms a summary first (plan 4.1):
 * <ol>
 * <li>{@link #preparePack(File)} copies the file to {@code packs/.staging/<uuid>.twvm},
 * applies the pack rules ({@link PackVerifier}), compares the version with the installed
 * pack of the same id (only a higher version is accepted) and computes the
 * {@link Summary}: models that will be new, updated, overridden (with their current
 * owner), removed, or shadowed by a pack installed later. Nothing under {@code packs/}
 * other than the staging file is touched. A rejected pack throws {@link Rejected}.</li>
 * <li>{@link #commitPack(Staged)} verifies the staged file again, extracts it to a
 * temporary folder, swaps that folder into {@code packs/<id>/} by renaming, updates
 * {@code packs/state.json} and deletes the staging file. The caller then registers the
 * models again ({@link #sources}). {@link #cancel(Staged)} only deletes the staging
 * file.</li>
 * </ol>
 *
 * <p>Every entry point uses these two calls: the {@code import/} folder scanned at start
 * ({@link PackImportController}) and, later, the Import Manager resolver (S5), which must
 * return from {@code beginImport()} after {@link #preparePack} and confirm on the UI
 * thread.
 *
 * <p>Install order: a pack id gets the next {@code order} when it is first installed and
 * keeps it when upgraded, so an upgrade never overrides packs that were installed after
 * it. {@code builtin} always comes first.
 */
final class PackInstaller {

    private static final String TAG = TwVehicleModelsPlugin.TAG;

    static final String PACKS = "packs";
    static final String STAGING = ".staging";
    static final String STATE = "state.json";
    static final String IMPORT = "import";
    static final String REJECTED = "rejected";
    static final String CANCELLED = "cancelled";
    static final String EXTENSION = ".twvm";
    private static final String TMP_PREFIX = ".tmp-";
    private static final String OLD_PREFIX = ".old-";

    /** A pack that failed the rules or the version check. */
    static final class Rejected extends Exception {
        final List<String> reasons;

        Rejected(List<String> reasons) {
            super(reasons.isEmpty() ? "rejected" : reasons.get(0));
            this.reasons = reasons;
        }

        Rejected(String reason) {
            this(Collections.singletonList(reason));
        }
    }

    /** What installing a pack changes, for the confirmation dialog. */
    static final class Summary {
        String packId, title;
        int version;
        /** Installed version of the same id, or 0. */
        int installedVersion;
        final List<String> added = new ArrayList<>();
        final List<String> updated = new ArrayList<>();
        /** category/name -> current owner "id@version" that will be replaced. */
        final Map<String, String> overridden = new LinkedHashMap<>();
        /** category/name -> owner afterwards ("id@version"), or null when none. */
        final Map<String, String> removed = new LinkedHashMap<>();
        /** category/name -> later pack that keeps the name ("id@version"). */
        final Map<String, String> shadowed = new LinkedHashMap<>();
        int unchanged;
    }

    /** A verified pack in {@code packs/.staging/}, waiting for confirmation. */
    static final class Staged {
        final File file;
        final File source;
        final Summary summary;

        Staged(File file, File source, Summary summary) {
            this.file = file;
            this.source = source;
            this.summary = summary;
        }
    }

    private final AssetModelSource builtin;
    private final String pluginVersion;
    private final File root;
    private final File packsDir;
    private final File stagingDir;
    private final File stateFile;

    PackInstaller(AssetModelSource builtin, String pluginVersion) {
        this.builtin = builtin;
        this.pluginVersion = pluginVersion;
        this.root = builtin.root();
        this.packsDir = new File(root, PACKS);
        this.stagingDir = new File(packsDir, STAGING);
        this.stateFile = new File(packsDir, STATE);
    }

    String pluginVersion() {
        return pluginVersion;
    }

    File importDir() {
        return new File(root, IMPORT);
    }

    /** {@code atak/tools/tw_vehicle_models/packs/}. */
    File packsDir() {
        return packsDir;
    }

    /** The built-in source (APK assets). */
    AssetModelSource builtin() {
        return builtin;
    }

    synchronized PackState loadState() {
        return PackState.load(stateFile);
    }

    /**
     * Record what a registration applied: the overrides and the models in effect. Writes
     * {@code state.json} only when either changed.
     */
    synchronized void saveRegistration(PackRegistry.Result result) {
        PackState state = PackState.load(stateFile);
        if (state.overrides.equals(result.overrides)
                && result.registered.equals(state.registered))
            return;
        state.overrides.clear();
        state.overrides.addAll(result.overrides);
        state.registered = new ArrayList<>(result.registered);
        try {
            state.save(stateFile);
        } catch (Exception e) {
            Log.e(TAG, "Failed to write " + stateFile, e);
        }
    }

    // =====================================================================================
    // Start-up
    // =====================================================================================

    /**
     * Clean up after an interrupted run: delete staging files and temporary folders, and
     * put back a pack folder that a swap had moved aside but not replaced.
     */
    synchronized void recover() {
        FileSystemUtils.delete(stagingDir);
        File[] files = IOProviderFactory.listFiles(packsDir);
        if (files == null)
            return;
        for (File f : files) {
            String n = f.getName();
            if (n.startsWith(TMP_PREFIX)) {
                FileSystemUtils.delete(f);
            } else if (n.startsWith(OLD_PREFIX) && n.length() > OLD_PREFIX.length() + 37) {
                // .old-<id>-<uuid>
                String id = n.substring(OLD_PREFIX.length(), n.length() - 37);
                File dir = new File(packsDir, id);
                if (!IOProviderFactory.exists(dir) && IOProviderFactory.renameTo(f, dir))
                    Log.w(TAG, "Restored pack folder " + dir + " after an interrupted install");
                else
                    FileSystemUtils.delete(f);
            }
        }
        File tmpState = new File(packsDir, STATE + ".tmp");
        if (IOProviderFactory.exists(tmpState))
            IOProviderFactory.delete(tmpState);
    }

    /**
     * The sources to register, {@code builtin} first and then the installed packs in
     * install order. Packs listed in {@code state.json} whose folder was deleted are
     * dropped from it (removing a pack folder restores the models it had overridden).
     * Folders under {@code packs/} that {@code state.json} does not list are ignored.
     */
    synchronized List<ModelSource> sources() {
        PackState state = PackState.load(stateFile);
        List<ModelSource> list = new ArrayList<>();
        list.add(builtin);
        boolean changed = false;
        for (PackState.Pack p : state.inOrder()) {
            File dir = new File(packsDir, p.id);
            if (!IOProviderFactory.exists(new File(dir, PackVerifier.PACK_JSON))) {
                Log.w(TAG, "Pack " + p.id + "@" + p.version + " folder is gone; "
                        + "removed from " + STATE);
                state.packs.remove(p);
                changed = true;
                continue;
            }
            list.add(new PackModelSource(p.id, dir));
        }
        if (changed) {
            try {
                state.save(stateFile);
            } catch (Exception e) {
                Log.e(TAG, "Failed to write " + stateFile, e);
            }
        }
        String[] names = IOProviderFactory.list(packsDir);
        for (int i = 0; names != null && i < names.length; i++) {
            String n = names[i];
            if (!n.startsWith(".") && !n.equals(STATE) && state.find(n) == null
                    && IOProviderFactory.isDirectory(new File(packsDir, n)))
                Log.w(TAG, "Ignoring " + new File(packsDir, n) + ": not in " + STATE);
        }
        return list;
    }

    // =====================================================================================
    // prepare / commit / cancel
    // =====================================================================================

    /**
     * Copy {@code source} to the staging folder, check it and compute the summary.
     * {@code source} itself is never changed.
     */
    Staged preparePack(File source) throws Rejected {
        long size = IOProviderFactory.length(source);
        if (size > PackVerifier.MAX_PACK_BYTES)
            throw new Rejected("pack: " + size + " bytes, over "
                    + PackVerifier.MAX_PACK_BYTES);
        if (!IOProviderFactory.exists(stagingDir) && !IOProviderFactory.mkdirs(stagingDir))
            throw new Rejected("cannot create " + stagingDir);
        File staged = new File(stagingDir, UUID.randomUUID() + EXTENSION);
        try {
            copyLimited(source, staged, PackVerifier.MAX_PACK_BYTES);
        } catch (Exception e) {
            FileSystemUtils.delete(staged);
            throw new Rejected("cannot copy " + source.getName() + ": " + e.getMessage());
        }
        try {
            PackVerifier.Result r = PackVerifier.verify(staged, pluginVersion);
            if (!r.ok())
                throw new Rejected(r.problems);
            Summary summary;
            synchronized (this) {
                checkVersion(r.pack, PackState.load(stateFile));
                summary = summarize(r);
            }
            Log.i(TAG, "Prepared pack " + summary.packId + "@" + summary.version + " from "
                    + source + ": " + summary.added.size() + " new, "
                    + summary.updated.size() + " updated, " + summary.overridden.size()
                    + " overridden, " + summary.removed.size() + " removed, "
                    + summary.shadowed.size() + " shadowed");
            return new Staged(staged, source, summary);
        } catch (Rejected e) {
            FileSystemUtils.delete(staged);
            throw e;
        } catch (Exception e) {
            FileSystemUtils.delete(staged);
            throw new Rejected("cannot check " + source.getName() + ": " + e);
        }
    }

    /** Install a staged pack. Throws {@link Rejected} when it no longer passes. */
    synchronized void commitPack(Staged staged) throws Rejected {
        File tmp = null;
        try {
            PackVerifier.Result r = PackVerifier.verify(staged.file, pluginVersion);
            if (!r.ok())
                throw new Rejected(r.problems);
            PackState state = PackState.load(stateFile);
            checkVersion(r.pack, state);
            String id = r.pack.getString("id");
            int version = r.pack.getInt("version");
            String title = r.pack.getString("title");

            tmp = new File(packsDir, TMP_PREFIX + UUID.randomUUID());
            if (!IOProviderFactory.mkdirs(tmp))
                throw new Rejected("cannot create " + tmp);
            PackVerifier.extract(staged.file, r, tmp);

            // Swap: packs/<id> -> .old-<id>-<uuid>, tmp -> packs/<id>
            File dir = new File(packsDir, id);
            File old = null;
            if (IOProviderFactory.exists(dir)) {
                old = new File(packsDir, OLD_PREFIX + id + "-" + UUID.randomUUID());
                if (!IOProviderFactory.renameTo(dir, old))
                    throw new Rejected("cannot move " + dir + " aside");
            }
            if (!IOProviderFactory.renameTo(tmp, dir)) {
                if (old != null)
                    IOProviderFactory.renameTo(old, dir);
                throw new Rejected("cannot move " + tmp + " to " + dir);
            }
            tmp = null;

            String now = PackState.now();
            PackState.Pack p = state.find(id);
            if (p == null) {
                p = new PackState.Pack();
                p.id = id;
                p.order = state.nextOrder++;
                p.installedAt = now;
                state.packs.add(p);
            }
            p.version = version;
            p.title = title;
            p.updatedAt = now;
            try {
                state.save(stateFile);
            } catch (Exception e) {
                // Leave the old folder in place of the new one: state and folder agree
                FileSystemUtils.delete(dir);
                if (old != null)
                    IOProviderFactory.renameTo(old, dir);
                throw new Rejected("cannot write " + stateFile + ": " + e.getMessage());
            }
            if (old != null)
                FileSystemUtils.delete(old);

            // Stale palette icons (updated or overridden models) are deleted by the
            // registry, which compares the models in effect before and after

            Log.i(TAG, "Installed pack " + id + "@" + version + " (order " + p.order + ")");
        } catch (Rejected e) {
            throw e;
        } catch (Exception e) {
            throw new Rejected("install failed: " + e);
        } finally {
            if (tmp != null)
                FileSystemUtils.delete(tmp);
            FileSystemUtils.delete(staged.file);
        }
    }

    /** Forget a staged pack. */
    void cancel(Staged staged) {
        FileSystemUtils.delete(staged.file);
    }

    /**
     * Uninstall a pack (S9): move {@code packs/<id>/} aside to a temporary folder, drop the
     * pack from {@code state.json}, then delete the folder. When {@code state.json} cannot be
     * written the folder is put back. An interrupted removal leaves a {@code .tmp-*} folder
     * that {@link #recover()} deletes. The caller registers the models again
     * ({@link #sources}); models the pack had overridden then come back from their earlier
     * source. Reinstalling the id later gives it a new install order.
     */
    synchronized void removePack(String id) throws Rejected {
        PackState state = PackState.load(stateFile);
        PackState.Pack p = state.find(id);
        if (p == null)
            throw new Rejected("pack " + id + " is not installed");
        File dir = new File(packsDir, id);
        File tmp = new File(packsDir, TMP_PREFIX + UUID.randomUUID());
        boolean moved = false;
        if (IOProviderFactory.exists(dir)) {
            if (!IOProviderFactory.renameTo(dir, tmp))
                throw new Rejected("cannot move " + dir + " aside");
            moved = true;
        }
        state.packs.remove(p);
        try {
            state.save(stateFile);
        } catch (Exception e) {
            if (moved)
                IOProviderFactory.renameTo(tmp, dir);
            throw new Rejected("cannot write " + stateFile + ": " + e.getMessage());
        }
        if (moved)
            FileSystemUtils.delete(tmp);
        Log.i(TAG, "Removed pack " + id + "@" + p.version + " (order " + p.order + ")");
    }

    private void checkVersion(JSONObject pack, PackState state) throws Exception {
        String id = pack.getString("id");
        int version = pack.getInt("version");
        PackState.Pack installed = state.find(id);
        if (installed != null && version <= installed.version)
            throw new Rejected("pack " + id + " version " + version
                    + " is not higher than the installed version " + installed.version);
    }

    // =====================================================================================
    // Summary
    // =====================================================================================

    /** One model as a source provides it. */
    private static final class Model {
        String owner;   // "id@version"
        String id;
        String sha;
        String file;
    }

    /** category/name -> model of one catalog. */
    private static Map<String, Model> models(String id, String version, JSONObject catalog)
            throws Exception {
        Map<String, Model> map = new LinkedHashMap<>();
        JSONArray cats = catalog.getJSONArray("categories");
        for (int i = 0; i < cats.length(); i++) {
            JSONObject c = cats.getJSONObject(i);
            JSONArray vs = c.getJSONArray("vehicles");
            for (int j = 0; j < vs.length(); j++) {
                JSONObject v = vs.getJSONObject(j);
                Model m = new Model();
                m.id = id;
                m.owner = id + "@" + version;
                m.sha = v.optString("sha256", "");
                m.file = c.optString("directory") + "/" + v.optString("file");
                map.put(c.getString("name") + "/" + v.getString("name"), m);
            }
        }
        return map;
    }

    /** Effective owner of every name when the catalogs are registered in this order. */
    private static Map<String, Model> resolve(List<Map<String, Model>> ordered) {
        Map<String, Model> out = new LinkedHashMap<>();
        for (Map<String, Model> m : ordered)
            out.putAll(m);
        return out;
    }

    private Summary summarize(PackVerifier.Result r) throws Exception {
        Summary s = new Summary();
        s.packId = r.pack.getString("id");
        s.version = r.pack.getInt("version");
        s.title = r.pack.getString("title");
        Map<String, Model> candidate = models(s.packId, String.valueOf(s.version), r.catalog);

        // Installed sources, in registration order
        List<String> ids = new ArrayList<>();
        List<Map<String, Model>> before = new ArrayList<>();
        JSONObject builtinCatalog = builtin.readCatalog();
        ids.add(AssetModelSource.ID);
        before.add(models(AssetModelSource.ID, builtin.version(builtinCatalog),
                builtinCatalog));
        PackState state = PackState.load(stateFile);
        for (PackState.Pack p : state.inOrder()) {
            File dir = new File(packsDir, p.id);
            try {
                JSONObject cat = PackModelSource.read(new File(dir,
                        PackVerifier.CATALOG_JSON));
                ids.add(p.id);
                before.add(models(p.id, String.valueOf(p.version), cat));
                if (p.id.equals(s.packId))
                    s.installedVersion = p.version;
            } catch (Exception e) {
                Log.w(TAG, "Summary: cannot read installed pack " + p.id, e);
            }
        }
        // The candidate replaces its own earlier version in place, or goes last
        List<Map<String, Model>> after = new ArrayList<>(before);
        int slot = ids.indexOf(s.packId);
        Map<String, Model> oldOwn = slot >= 0 ? before.get(slot)
                : Collections.<String, Model> emptyMap();
        if (slot >= 0)
            after.set(slot, candidate);
        else
            after.add(candidate);

        Map<String, Model> b = resolve(before), a = resolve(after);
        Set<String> keys = new LinkedHashSet<>(b.keySet());
        keys.addAll(a.keySet());
        for (String key : keys) {
            Model mb = b.get(key), ma = a.get(key);
            boolean nowOurs = ma != null && ma.id.equals(s.packId);
            boolean wasOurs = mb != null && mb.id.equals(s.packId);
            if (nowOurs) {
                if (mb == null)
                    s.added.add(key);
                else if (wasOurs) {
                    if (mb.sha.equals(ma.sha) && mb.file.equals(ma.file))
                        s.unchanged++;
                    else
                        s.updated.add(key);
                } else
                    s.overridden.put(key, mb.owner);
            } else if (candidate.containsKey(key)) {
                // In the pack, but a pack installed later keeps the name
                s.shadowed.put(key, ma.owner);
            } else if (oldOwn.containsKey(key)) {
                // In the installed version only
                s.removed.put(key, ma == null ? null : ma.owner);
            }
        }
        return s;
    }

    // =====================================================================================
    // import/ folder
    // =====================================================================================

    /** {@code *.twvm} files in {@code import/}, sorted by name. */
    List<File> pendingImports() {
        File dir = importDir();
        if (!IOProviderFactory.exists(dir))
            IOProviderFactory.mkdirs(dir);
        File[] files = IOProviderFactory.listFiles(dir);
        List<File> out = new ArrayList<>();
        if (files == null)
            return out;
        Arrays.sort(files);
        for (File f : files) {
            if (IOProviderFactory.isFile(f)
                    && f.getName().toLowerCase(java.util.Locale.ROOT).endsWith(EXTENSION))
                out.add(f);
        }
        return out;
    }

    /** Move an import file to {@code import/rejected/} with a {@code .reason.txt}. */
    File moveToRejected(File f, List<String> reasons) {
        File dst = moveTo(f, REJECTED);
        File reason = new File(dst.getParentFile(), dst.getName() + ".reason.txt");
        StringBuilder sb = new StringBuilder();
        sb.append("Rejected ").append(f.getName()).append(" at ").append(PackState.now())
                .append(" by plugin ").append(pluginVersion).append(":\n");
        for (String r : reasons)
            sb.append("  ").append(r).append('\n');
        try (OutputStream os = IOProviderFactory.getOutputStream(reason)) {
            os.write(sb.toString().getBytes(StandardCharsets.UTF_8));
        } catch (Exception e) {
            Log.w(TAG, "Failed to write " + reason, e);
        }
        return dst;
    }

    /** Move an import file to {@code import/cancelled/}, so it is not offered again. */
    File moveToCancelled(File f) {
        return moveTo(f, CANCELLED);
    }

    /**
     * Copy a {@code .twvm} picked in the settings screen into {@code import/}, under a
     * name that is not taken yet, so that it goes through the same folder-drop flow
     * ({@link PackImportController}). {@code src} itself is never changed. The copy is
     * written as a hidden {@code .part} file first, so a scan never sees half a pack.
     */
    File copyToImport(File src) throws Exception {
        long size = IOProviderFactory.length(src);
        if (size > PackVerifier.MAX_PACK_BYTES)
            throw new Exception(size + " bytes, over " + PackVerifier.MAX_PACK_BYTES);
        File dir = importDir();
        if (!IOProviderFactory.exists(dir) && !IOProviderFactory.mkdirs(dir))
            throw new Exception("cannot create " + dir);
        String name = src.getName();
        if (!name.toLowerCase(java.util.Locale.ROOT).endsWith(EXTENSION))
            name = name + EXTENSION;
        File dst = new File(dir, name);
        for (int i = 1; IOProviderFactory.exists(dst); i++)
            dst = new File(dir, stem(name) + "-" + i + EXTENSION);
        File part = new File(dir, "." + dst.getName() + ".part");
        try {
            copyLimited(src, part, PackVerifier.MAX_PACK_BYTES);
            if (!IOProviderFactory.renameTo(part, dst))
                throw new Exception("cannot rename " + part + " to " + dst);
        } finally {
            if (IOProviderFactory.exists(part))
                FileSystemUtils.delete(part);
        }
        Log.i(TAG, "Copied " + src + " to " + dst);
        return dst;
    }

    /** Delete an import file after it was installed. */
    void deleteImported(File f) {
        FileSystemUtils.delete(f);
    }

    private File moveTo(File f, String sub) {
        File dir = new File(f.getParentFile(), sub);
        if (!IOProviderFactory.exists(dir))
            IOProviderFactory.mkdirs(dir);
        File dst = new File(dir, f.getName());
        for (int i = 1; IOProviderFactory.exists(dst); i++)
            dst = new File(dir, stem(f.getName()) + "-" + i + EXTENSION);
        if (!IOProviderFactory.renameTo(f, dst)) {
            try {
                FileSystemUtils.copyFile(f, dst);
                FileSystemUtils.delete(f);
            } catch (Exception e) {
                Log.e(TAG, "Failed to move " + f + " to " + dir, e);
            }
        }
        return dst;
    }

    private static String stem(String name) {
        int dot = name.lastIndexOf('.');
        return dot > 0 ? name.substring(0, dot) : name;
    }

    private static void copyLimited(File src, File dst, long limit) throws Exception {
        try (InputStream is = IOProviderFactory.getInputStream(src);
                OutputStream os = IOProviderFactory.getOutputStream(dst)) {
            byte[] buf = new byte[65536];
            long total = 0;
            int n;
            while ((n = is.read(buf)) > 0) {
                total += n;
                if (total > limit)
                    throw new Exception("larger than " + limit + " bytes");
                os.write(buf, 0, n);
            }
        }
    }
}
