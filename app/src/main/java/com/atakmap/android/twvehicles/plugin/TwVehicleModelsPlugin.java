package com.atakmap.android.twvehicles.plugin;

import android.content.Context;
import android.content.res.AssetManager;

import com.atak.plugins.impl.PluginContextProvider;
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
import java.io.OutputStream;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import gov.tak.api.plugin.IPlugin;
import gov.tak.api.plugin.IServiceController;

/**
 * Registers the bundled vehicle models with the ATAK Vehicle Models palette.
 *
 * <p>Models ship in the plugin APK under {@code assets/tw_vehicle_models/}. ATAK loads vehicle
 * models from regular files, so every archive is extracted to
 * {@code atak/tools/tw_vehicle_models/} first. ATAK deletes a model file it fails to load, so a
 * missing archive is restored on the next start.
 *
 * <p>Updates are incremental: an archive is extracted again, and its cached palette icon
 * deleted, only when its SHA-256 differs from the catalog's. Archives and icons the catalog
 * no longer lists are removed.
 */
public class TwVehicleModelsPlugin implements IPlugin {

    private static final String TAG = "TwVehicleModelsPlugin";
    private static final String ASSET_DIR = "tw_vehicle_models";
    private static final String CATALOG = "catalog.json";
    private static final String VERSION_FILE = "version.txt";

    private final Context pluginContext;
    private final List<VehicleModelInfo> registered = new ArrayList<>();

    // Former "category/name" keys added to ATAK's lookup map, and that map
    private final List<String> aliasKeys = new ArrayList<>();
    private Map<String, VehicleModelInfo> lookup;

    public TwVehicleModelsPlugin(IServiceController serviceController) {
        PluginContextProvider provider = serviceController
                .getService(PluginContextProvider.class);
        pluginContext = provider != null ? provider.getPluginContext() : null;
    }

    @Override
    public void onStart() {
        if (pluginContext == null) {
            Log.e(TAG, "No plugin context; vehicle models were not registered");
            return;
        }
        try {
            registerAll();
        } catch (Exception e) {
            Log.e(TAG, "Failed to register vehicle models", e);
        }
    }

    @Override
    public void onStop() {
        VehicleModelCache cache = VehicleModelCache.getInstance();
        if (lookup != null) {
            synchronized (lookup) {
                for (String key : aliasKeys)
                    lookup.remove(key);
            }
        }
        aliasKeys.clear();
        lookup = null;
        for (VehicleModelInfo info : registered)
            cache.removeVehicle(info);
        registered.clear();
    }

    private void registerAll() throws Exception {
        AssetManager assets = pluginContext.getAssets();
        JSONObject catalog = new JSONObject(new String(
                readAll(assets.open(ASSET_DIR + "/" + CATALOG)),
                StandardCharsets.UTF_8));
        String version = String.valueOf(catalog.getInt("version"));

        File root = FileSystemUtils.getItem("tools/" + ASSET_DIR);
        if (!IOProviderFactory.exists(root) && !IOProviderFactory.mkdirs(root)) {
            Log.e(TAG, "Failed to create " + root);
            return;
        }

        File versionFile = new File(root, VERSION_FILE);
        int updated = 0, removed = 0;

        VehicleModelCache cache = VehicleModelCache.getInstance();
        Set<String> categoryNames = new LinkedHashSet<>();
        JSONArray categories = catalog.getJSONArray("categories");
        for (int i = 0; i < categories.length(); i++) {
            JSONObject category = categories.getJSONObject(i);
            String categoryName = category.getString("name");
            String dirName = category.getString("directory");
            categoryNames.add(categoryName);

            File dir = new File(root, dirName);
            if (!IOProviderFactory.exists(dir) && !IOProviderFactory.mkdirs(dir)) {
                Log.e(TAG, "Failed to create " + dir);
                continue;
            }

            File iconDir = new File(VehicleModelCache.ICON_DIR, FileSystemUtils
                    .sanitizeWithSpacesAndSlashes(categoryName));
            Set<String> archives = new HashSet<>();
            Set<String> icons = new HashSet<>();
            JSONArray vehicles = category.getJSONArray("vehicles");
            for (int j = 0; j < vehicles.length(); j++) {
                JSONObject vehicle = vehicles.getJSONObject(j);
                String name = vehicle.getString("name");
                String fileName = vehicle.getString("file");
                File file = new File(dir, fileName);
                String iconName = fileName.substring(0,
                        Math.max(0, fileName.lastIndexOf('.'))) + ".png";
                archives.add(fileName);
                icons.add(iconName);

                // An archive that differs from the catalog's is replaced, and the palette
                // icon rendered from it is dropped so that ATAK renders a new one
                String sha = vehicle.optString("sha256", "");
                if (!IOProviderFactory.exists(file)
                        || IOProviderFactory.length(file) == 0
                        || (!sha.isEmpty() && !sha.equalsIgnoreCase(sha256(file)))) {
                    String asset = ASSET_DIR + "/" + dirName + "/" + fileName;
                    if (!copyAsset(assets, asset, file)) {
                        Log.e(TAG, "Skipping " + name + ": cannot extract " + asset);
                        continue;
                    }
                    File icon = new File(iconDir, iconName);
                    if (IOProviderFactory.exists(icon))
                        FileSystemUtils.delete(icon);
                    updated++;
                }

                PointD offset = null;
                if (vehicle.has("offset")) {
                    JSONArray o = vehicle.getJSONArray("offset");
                    offset = new PointD(o.getDouble(0), o.getDouble(1),
                            o.getDouble(2));
                }

                if (cache.get(categoryName, name) != null) {
                    Log.w(TAG, "Vehicle model already registered: "
                            + categoryName + "/" + name);
                    continue;
                }
                VehicleModelInfo info = new VehicleModelInfo(categoryName, name,
                        file, offset);
                cache.addVehicle(info);
                registered.add(info);
                if (vehicle.has("aliases"))
                    addAliases(cache, info, vehicle.getJSONArray("aliases"));
            }
            // Models that left this category (moved, renamed file or removed)
            removed += removeUnlisted(dir, archives, ".zip");
            removed += removeUnlisted(iconDir, icons, ".png");
        }

        // Icon folders of category names this catalog no longer uses
        JSONArray retired = catalog.optJSONArray("retired_categories");
        for (int i = 0; retired != null && i < retired.length(); i++) {
            String categoryName = retired.getString(i);
            if (categoryNames.contains(categoryName))
                continue;
            File iconDir = new File(VehicleModelCache.ICON_DIR, FileSystemUtils
                    .sanitizeWithSpacesAndSlashes(categoryName));
            if (IOProviderFactory.exists(iconDir)) {
                FileSystemUtils.delete(iconDir);
                removed++;
            }
        }

        if (!version.equals(readText(versionFile)))
            writeText(versionFile, version);

        Log.d(TAG, "Updated " + updated + " archives, removed " + removed
                + " stale files");
        Log.d(TAG, "Registered " + registered.size() + " vehicle models and "
                + aliasKeys.size() + " aliases (catalog v" + version + ")");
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

    private static String sha256(File f) {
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

    /**
     * Make former category/name pairs resolve to {@code info}.
     *
     * <p>CoT and ATAK's item storage identify a vehicle model only by category and name.
     * {@link VehicleModelCache#addVehicle} would also list an alias in the palette, so the
     * alias is put straight into the cache's lookup map instead. An item imported through
     * an alias is created with the current model info and is saved under the current name.
     */
    private void addAliases(VehicleModelCache cache, VehicleModelInfo info,
            JSONArray aliases) throws Exception {
        if (lookup == null)
            lookup = findLookupMap(cache, info);
        if (lookup == null) {
            Log.w(TAG, "Vehicle model lookup map not found; aliases of "
                    + info.getUID() + " are not available");
            return;
        }
        for (int i = 0; i < aliases.length(); i++) {
            JSONObject alias = aliases.getJSONObject(i);
            String key = alias.getString("category") + "/" + alias.getString("name");
            synchronized (lookup) {
                if (lookup.containsKey(key)) {
                    Log.w(TAG, "Alias collides with a registered model: " + key);
                    continue;
                }
                lookup.put(key, info);
            }
            aliasKeys.add(key);
        }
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

    private static boolean copyAsset(AssetManager assets, String asset, File dst) {
        try (InputStream is = assets.open(asset);
                OutputStream os = IOProviderFactory.getOutputStream(dst)) {
            byte[] buf = new byte[8192];
            int n;
            while ((n = is.read(buf)) > 0)
                os.write(buf, 0, n);
        } catch (Exception e) {
            Log.e(TAG, "Failed to copy asset " + asset, e);
            return false;
        }
        return IOProviderFactory.exists(dst) && IOProviderFactory.length(dst) > 0;
    }

    private static byte[] readAll(InputStream in) throws Exception {
        try (InputStream is = in) {
            return FileSystemUtils.read(is);
        }
    }

    private static String readText(File f) {
        if (!IOProviderFactory.exists(f))
            return null;
        try (InputStream is = IOProviderFactory.getInputStream(f)) {
            return new String(FileSystemUtils.read(is), StandardCharsets.UTF_8).trim();
        } catch (Exception e) {
            return null;
        }
    }

    private static void writeText(File f, String text) {
        try (OutputStream os = IOProviderFactory.getOutputStream(f)) {
            os.write(text.getBytes(StandardCharsets.UTF_8));
        } catch (Exception e) {
            Log.w(TAG, "Failed to write " + f, e);
        }
    }
}
