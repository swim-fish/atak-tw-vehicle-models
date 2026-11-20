package com.atakmap.android.twvehicles.plugin;

import android.text.TextUtils;

import com.atakmap.android.vehicle.model.VehicleModelCache;
import com.atakmap.android.vehicle.model.VehicleModelInfo;
import com.atakmap.coremap.filesystem.FileSystemUtils;
import com.atakmap.coremap.io.IOProviderFactory;
import com.atakmap.coremap.log.Log;
import com.atakmap.math.PointD;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.InputStream;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Registers the models of one or more {@link ModelSource}s with ATAK's
 * {@link VehicleModelCache}, and removes them again.
 *
 * <p>For every source, in the order given: read the catalog; for each model, restore the
 * archive from the source when it is missing, empty or differs from the catalog's
 * SHA-256, and then delete the palette icon ATAK rendered from it; register the model and
 * its aliases; delete archives in the source's model folders that the catalog no longer
 * lists. After all sources: delete cached palette icons that no registered catalog lists
 * (icon folders are per category, and categories may be shared between sources), and the
 * icon folders of {@code retired_categories} no source uses.
 *
 * <p>Sources are given as {@code builtin} first, then the packs in install order. A model
 * whose category and name another source already registered here <b>overrides</b> it,
 * so the later source wins (README, "Overrides"): only the later model is registered,
 * aliases that pointed at the earlier model resolve to it, and one line is logged per
 * override: {@code Override <category/name>: <old>@<version> -> <new>@<version>}. A model
 * name also replaces an earlier source's alias of the same category/name, and a later
 * alias an earlier alias. Names registered by anything other than this registry are never
 * touched.
 *
 * <p>A registration is computed first and then applied to ATAK's cache as a diff against
 * what this registry registered before (nothing at startup): a category/name whose
 * effective archive (file, SHA-256, offset) is unchanged keeps its registered
 * {@link VehicleModelInfo}; a changed one is removed and the new one added back-to-back;
 * names no source provides any more are removed and new ones added; an alias is only
 * touched when its target changed or it went away. The cache is only changed while
 * holding its lock (the monitor of its lookup map, which {@link VehicleModelCache#get}
 * also takes), so ATAK never finds a registered name missing, also not while a pack is
 * installed at runtime. {@code addVehicle} cannot replace in place: it replaces the lookup
 * entry but appends to the category list, and {@code removeVehicle} removes the lookup
 * entry by name, so the old info is removed before the new one is added.
 *
 * <p>The palette icon of a model is only rendered again when it is deleted. ATAK keeps
 * one icon per category and archive stem ({@code .iconcache/<category>/<stem>.png}). The
 * models in effect after the previous registration ({@code registered} in
 * {@code packs/state.json}) are compared with the new ones, by icon file: an icon whose
 * model is no longer registered by any source (its pack was removed or no longer provides
 * it, or it was renamed or moved) is deleted, and so is an icon whose effective archive
 * changed (another SHA-256, for example a new override, an override that disappeared or a
 * pack update with a new archive). An icon whose effective archive stayed the same is
 * kept, also when only the version of a source changed. Nothing is deleted when nothing
 * changed. Icon folders of categories that the previous registration used and no source
 * uses now are deleted once they hold no icons; folders of categories this registry never
 * registered are never touched.
 */
final class PackRegistry {

    private static final String TAG = TwVehicleModelsPlugin.TAG;

    /** One registered model and the source it came from. */
    private static final class Reg {
        VehicleModelInfo info;
        String category, name, sourceId, version, file, sha;
        File path;
        PointD offset;
        // The archive was extracted again by this registration
        boolean restored;

        String key() {
            return category + "/" + name;
        }

        /** Same effective archive as {@code r}, so {@code r}'s registered info is kept. */
        boolean sameArchive(Reg r) {
            return !restored && path.equals(r.path) && sha.equalsIgnoreCase(r.sha)
                    && (offset == null ? r.offset == null
                            : r.offset != null && offset.x == r.offset.x
                                    && offset.y == r.offset.y && offset.z == r.offset.z);
        }
    }

    /** What one {@link #registerAll} applied, to be recorded in {@code packs/state.json}. */
    static final class Result {
        final List<PackState.OverrideRecord> overrides;
        final List<PackState.RegRecord> registered;

        Result(List<PackState.OverrideRecord> overrides,
                List<PackState.RegRecord> registered) {
            this.overrides = overrides;
            this.registered = registered;
        }
    }

    // "category/name" -> registered model, in registration order
    private final Map<String, Reg> registered = new LinkedHashMap<>();

    // Former "category/name" keys added to ATAK's lookup map -> target, and that map
    private final Map<String, VehicleModelInfo> aliases = new LinkedHashMap<>();
    private Map<String, VehicleModelInfo> lookup;

    /** State shared by the sources of one {@link #registerAll} call. */
    private static final class Run {
        int updated, removed;
        final Set<String> categoryNames = new LinkedHashSet<>();
        final Set<String> retired = new LinkedHashSet<>();
        // Icon folder -> icon file names that a registered catalog lists
        final Map<File, Set<String>> icons = new LinkedHashMap<>();
        final List<String> versions = new ArrayList<>();
        final List<PackState.OverrideRecord> overrides = new ArrayList<>();
        // The registration being computed: "category/name" -> model, in registration
        // order, and alias "category/name" -> "category/name" of its target model
        final Map<String, Reg> models = new LinkedHashMap<>();
        final Map<String, String> aliases = new LinkedHashMap<>();
    }

    /**
     * Register the models of {@code sources}, in order; later sources override earlier
     * ones. {@code previous} are the models in effect after the last registration, or null
     * when they were never recorded (then only the per-archive checks delete icons).
     * Returns the overrides applied now and the models in effect, to be recorded in
     * {@code packs/state.json}.
     */
    synchronized Result registerAll(List<? extends ModelSource> sources,
            List<PackState.RegRecord> previous) {
        Run run = new Run();
        for (ModelSource source : sources) {
            if (!source.open())
                continue;
            try {
                String version = register(source, run);
                run.versions.add(AssetModelSource.ID.equals(source.id())
                        ? "catalog v" + version
                        : source.id() + "@" + version);
            } catch (Exception e) {
                Log.e(TAG, "Failed to register vehicle models of " + source.id(), e);
            }
        }
        apply(run);

        List<PackState.RegRecord> now = new ArrayList<>();
        for (Reg r : registered.values())
            now.add(new PackState.RegRecord(r.category, r.name, r.sourceId, r.file, r.sha));

        // Icons whose model is gone or whose effective archive changed
        if (previous != null)
            removeStaleIcons(previous, now, run);

        // Models that left a category (moved, renamed file or removed)
        for (Map.Entry<File, Set<String>> e : run.icons.entrySet())
            run.removed += removeUnlisted(e.getKey(), e.getValue(), ".png");

        // Icon folders of categories that only sources gone now used
        if (previous != null) {
            Set<String> gone = new LinkedHashSet<>();
            for (PackState.RegRecord r : previous)
                gone.add(r.category);
            gone.removeAll(run.categoryNames);
            for (String categoryName : gone) {
                File iconDir = iconDir(categoryName);
                if (IOProviderFactory.exists(iconDir) && !hasIcons(iconDir)) {
                    FileSystemUtils.delete(iconDir);
                    run.removed++;
                }
            }
        }

        // Icon folders of category names no catalog uses any more
        for (String categoryName : run.retired) {
            if (run.categoryNames.contains(categoryName))
                continue;
            File iconDir = iconDir(categoryName);
            if (IOProviderFactory.exists(iconDir)) {
                FileSystemUtils.delete(iconDir);
                run.removed++;
            }
        }

        Log.d(TAG, "Updated " + run.updated + " archives, removed " + run.removed
                + " stale files");
        Log.d(TAG, "Registered " + registered.size() + " vehicle models and "
                + aliases.size() + " aliases ("
                + TextUtils.join(", ", run.versions) + ")");
        return new Result(run.overrides, now);
    }

    /**
     * Delete the icons that differ between two registrations. Icons are compared by file
     * ({@code <category>/<archive stem>.png}); an archive is identified by its SHA-256, or
     * by its source when the catalog gives none.
     */
    private static void removeStaleIcons(List<PackState.RegRecord> before,
            List<PackState.RegRecord> after, Run run) {
        Map<File, String> b = iconStates(before), a = iconStates(after);
        for (Map.Entry<File, String> e : b.entrySet()) {
            if (!e.getValue().equals(a.get(e.getKey())))
                deleteIcon(e.getKey(), run);
        }
        for (File icon : a.keySet()) {
            if (!b.containsKey(icon))
                deleteIcon(icon, run);
        }
    }

    private static Map<File, String> iconStates(List<PackState.RegRecord> records) {
        Map<File, String> map = new LinkedHashMap<>();
        for (PackState.RegRecord r : records) {
            map.put(new File(iconDir(r.category), iconName(r.file)), r.sha.isEmpty()
                    ? "source:" + r.sourceId
                    : r.sha.toLowerCase(Locale.ROOT));
        }
        return map;
    }

    /** True when {@code dir} holds a palette icon or a folder. */
    private static boolean hasIcons(File dir) {
        File[] files = IOProviderFactory.listFiles(dir);
        if (files == null)
            return false;
        for (File f : files) {
            if (IOProviderFactory.isDirectory(f)
                    || f.getName().toLowerCase(Locale.ROOT).endsWith(".png"))
                return true;
        }
        return false;
    }

    /** Remove every model and alias this registry added. */
    synchronized void unregisterAll() {
        VehicleModelCache cache = VehicleModelCache.getInstance();
        if (lookup != null) {
            synchronized (lookup) {
                for (Map.Entry<String, VehicleModelInfo> e : aliases.entrySet()) {
                    if (lookup.get(e.getKey()) == e.getValue())
                        lookup.remove(e.getKey());
                }
            }
        }
        aliases.clear();
        lookup = null;
        for (Reg r : registered.values())
            cache.removeVehicle(r.info);
        registered.clear();
    }

    /** Apply one source's catalog; returns the source's version label. */
    private String register(ModelSource source, Run run) throws Exception {
        JSONObject catalog = source.readCatalog();
        String version = source.version(catalog);

        VehicleModelCache cache = VehicleModelCache.getInstance();
        JSONArray categories = catalog.getJSONArray("categories");
        for (int i = 0; i < categories.length(); i++) {
            JSONObject category = categories.getJSONObject(i);
            String categoryName = category.getString("name");
            String dirName = category.getString("directory");
            run.categoryNames.add(categoryName);

            File dir = source.modelDir(dirName);
            if (!IOProviderFactory.exists(dir) && !IOProviderFactory.mkdirs(dir)) {
                Log.e(TAG, "Failed to create " + dir);
                continue;
            }

            File iconDir = iconDir(categoryName);
            Set<String> archives = new HashSet<>();
            Set<String> icons = run.icons.get(iconDir);
            if (icons == null) {
                icons = new HashSet<>();
                run.icons.put(iconDir, icons);
            }
            JSONArray vehicles = category.getJSONArray("vehicles");
            for (int j = 0; j < vehicles.length(); j++) {
                JSONObject vehicle = vehicles.getJSONObject(j);
                String name = vehicle.getString("name");
                String fileName = vehicle.getString("file");
                File file = new File(dir, fileName);
                String iconName = iconName(fileName);
                archives.add(fileName);
                icons.add(iconName);

                // An archive that differs from the catalog's is replaced, and the palette
                // icon rendered from it is dropped so that ATAK renders a new one
                String sha = vehicle.optString("sha256", "");
                boolean restored = false;
                if (!IOProviderFactory.exists(file)
                        || IOProviderFactory.length(file) == 0
                        || (!sha.isEmpty() && !sha.equalsIgnoreCase(sha256(file)))) {
                    if (!source.restore(dirName, fileName, file)) {
                        Log.e(TAG, "Skipping " + name + ": cannot extract "
                                + source.location(dirName, fileName));
                        continue;
                    }
                    File icon = new File(iconDir, iconName);
                    if (IOProviderFactory.exists(icon))
                        FileSystemUtils.delete(icon);
                    run.updated++;
                    restored = true;
                }

                PointD offset = null;
                JSONArray o = vehicle.optJSONArray("offset");
                if (o != null)
                    offset = new PointD(o.getDouble(0), o.getDouble(1), o.getDouble(2));

                String key = categoryName + "/" + name;
                Reg previous = run.models.get(key);
                if (previous == null && run.aliases.containsKey(key)) {
                    // A model name wins over an earlier source's alias
                    run.aliases.remove(key);
                } else if (previous == null && !ours(key)
                        && cache.get(categoryName, name) != null) {
                    Log.w(TAG, "Vehicle model already registered by someone else: " + key);
                    continue;
                }
                Reg reg = new Reg();
                reg.category = categoryName;
                reg.name = name;
                reg.sourceId = source.id();
                reg.version = version;
                reg.file = fileName;
                reg.sha = sha;
                reg.path = file;
                reg.offset = offset;
                reg.restored = restored;
                if (previous != null) {
                    // Later source wins (README, "Overrides"); aliases name the key, so
                    // the ones that resolved to the earlier model resolve to this one
                    run.models.remove(key);
                    PackState.OverrideRecord ov = new PackState.OverrideRecord(categoryName, name,
                            previous.sourceId, previous.version, reg.sourceId, version);
                    Log.i(TAG, ov.toString());
                    run.overrides.add(ov);
                }
                run.models.put(key, reg);
                JSONArray al = vehicle.optJSONArray("aliases");
                for (int k = 0; al != null && k < al.length(); k++) {
                    JSONObject alias = al.getJSONObject(k);
                    String aliasCategory = alias.getString("category");
                    String aliasName = alias.getString("name");
                    String aliasKey = aliasCategory + "/" + aliasName;
                    // A later source's alias replaces an earlier one of ours
                    if (run.models.containsKey(aliasKey) || (!ours(aliasKey)
                            && cache.get(aliasCategory, aliasName) != null)) {
                        Log.w(TAG, "Alias collides with a registered model: " + aliasKey);
                        continue;
                    }
                    run.aliases.remove(aliasKey);
                    run.aliases.put(aliasKey, key);
                }
            }
            run.removed += removeUnlisted(dir, archives, ".zip");
        }

        JSONArray retired = catalog.optJSONArray("retired_categories");
        for (int i = 0; retired != null && i < retired.length(); i++)
            run.retired.add(retired.getString(i));

        source.applied(String.valueOf(catalog.getInt("version")));
        return version;
    }

    static File iconDir(String categoryName) {
        return new File(VehicleModelCache.ICON_DIR, FileSystemUtils
                .sanitizeWithSpacesAndSlashes(categoryName));
    }

    /** Palette icon file name of an archive: {@code <archive stem>.png}. */
    static String iconName(String archiveName) {
        return archiveName.substring(0, Math.max(0, archiveName.lastIndexOf('.')))
                + ".png";
    }

    private static void deleteIcon(File icon, Run run) {
        if (icon != null && IOProviderFactory.exists(icon)) {
            FileSystemUtils.delete(icon);
            run.removed++;
        }
    }

    /** Delete the files in {@code dir} with this extension that are not in {@code keep}. */
    private static int removeUnlisted(File dir, Set<String> keep, String extension) {
        String[] names = IOProviderFactory.list(dir);
        int n = 0;
        if (names == null)
            return n;
        for (String name : names) {
            if (name.endsWith(extension) && !keep.contains(name)) {
                FileSystemUtils.delete(new File(dir, name));
                n++;
            }
        }
        return n;
    }

    static String sha256(File f) {
        try (InputStream is = IOProviderFactory.getInputStream(f)) {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] buf = new byte[8192];
            int n;
            while ((n = is.read(buf)) > 0)
                md.update(buf, 0, n);
            StringBuilder sb = new StringBuilder();
            for (byte b : md.digest())
                sb.append(String.format("%02x", b));
            return sb.toString();
        } catch (Exception e) {
            return "";
        }
    }

    /** True when this registry registered {@code key} (model or alias) before. */
    private boolean ours(String key) {
        return registered.containsKey(key) || aliases.containsKey(key);
    }

    /**
     * Apply the computed registration to ATAK's cache as a diff against what is registered
     * now. Unchanged names are not touched; a changed name is removed and added again
     * while holding the cache's lock, so a lookup never misses it.
     *
     * <p>CoT and ATAK's item storage identify a vehicle model only by category and name.
     * {@link VehicleModelCache#addVehicle} would also list an alias in the palette, so an
     * alias is put straight into the cache's lookup map instead. An item imported through
     * an alias is created with the current model info and is saved under the current name.
     */
    private void apply(Run run) {
        VehicleModelCache cache = VehicleModelCache.getInstance();
        boolean initial = registered.isEmpty() && aliases.isEmpty();
        if (lookup == null && !registered.isEmpty())
            lookup = findLookupMap(cache, registered.values().iterator().next().info);
        int added = 0, changed = 0, kept = 0, removedModels = 0, aliasChanges = 0;
        Map<String, VehicleModelInfo> newAliases = new LinkedHashMap<>();
        Set<String> noAliases = new LinkedHashSet<>();
        // VehicleModelCache synchronizes on its lookup map (monitors are reentrant); when
        // it was not found, each cache call still locks on its own
        Object lock = lookup != null ? lookup : new Object();
        synchronized (lock) {
            // Aliases that go away (an alias key that becomes a model is added below)
            for (Map.Entry<String, VehicleModelInfo> e : aliases.entrySet()) {
                if (run.aliases.containsKey(e.getKey()) || lookup == null)
                    continue;
                if (lookup.get(e.getKey()) == e.getValue())
                    lookup.remove(e.getKey());
                aliasChanges++;
            }
            // Models no source provides any more
            for (Reg old : registered.values()) {
                if (!run.models.containsKey(old.key())) {
                    cache.removeVehicle(old.info);
                    removedModels++;
                }
            }
            // New and changed models; unchanged ones keep their info
            for (Reg r : run.models.values()) {
                Reg old = registered.get(r.key());
                if (old != null && r.sameArchive(old)) {
                    r.info = old.info;
                    kept++;
                    continue;
                }
                r.info = new VehicleModelInfo(r.category, r.name, r.path, r.offset);
                if (old != null) {
                    // addVehicle would append a second palette entry, and removing the
                    // old info afterwards would drop the new lookup entry
                    cache.removeVehicle(old.info);
                    changed++;
                } else {
                    added++;
                }
                cache.addVehicle(r.info);
            }
            registered.clear();
            registered.putAll(run.models);

            if (lookup == null && !registered.isEmpty())
                lookup = findLookupMap(cache, registered.values().iterator().next().info);
            for (Map.Entry<String, String> e : run.aliases.entrySet()) {
                VehicleModelInfo target = registered.get(e.getValue()).info;
                if (lookup == null) {
                    noAliases.add(target.getUID());
                    continue;
                }
                synchronized (lookup) {
                    if (lookup.get(e.getKey()) != target) {
                        lookup.put(e.getKey(), target);
                        aliasChanges++;
                    }
                }
                newAliases.put(e.getKey(), target);
            }
            aliases.clear();
            aliases.putAll(newAliases);
        }
        for (String uid : noAliases)
            Log.w(TAG, "Vehicle model lookup map not found; aliases of " + uid
                    + " are not available");
        if (!initial)
            Log.d(TAG, "Registration diff: " + added + " added, " + changed + " changed, "
                    + removedModels + " removed, " + kept + " unchanged, " + aliasChanges
                    + " alias changes");
    }

    /**
     * Find the cache's "category/name" lookup map. The field is private and its name is
     * not stable across obfuscated builds, so it is identified by content: the map that
     * holds {@code probe} under its UID.
     */
    @SuppressWarnings("unchecked")
    private static Map<String, VehicleModelInfo> findLookupMap(VehicleModelCache cache,
            VehicleModelInfo probe) {
        for (Field field : VehicleModelCache.class.getDeclaredFields()) {
            if (Modifier.isStatic(field.getModifiers())
                    || !Map.class.isAssignableFrom(field.getType()))
                continue;
            try {
                field.setAccessible(true);
                Map<?, ?> map = (Map<?, ?>) field.get(cache);
                if (map != null && map.get(probe.getUID()) == probe)
                    return (Map<String, VehicleModelInfo>) map;
            } catch (Exception e) {
                Log.w(TAG, "Cannot inspect " + field.getName(), e);
            }
        }
        return null;
    }
}
