package com.atakmap.android.twvehicles.plugin;

import com.atakmap.coremap.filesystem.FileSystemUtils;
import com.atakmap.coremap.io.IOProviderFactory;
import com.atakmap.coremap.log.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Read-only views of the installed models for the settings screen: the built-in catalog,
 * the installed packs ({@code packs/state.json} with model and override counts), and an
 * offline check of the hash chain on the device.
 *
 * <p>The check never repairs anything. For {@code builtin} it compares every extracted
 * archive in {@code atak/tools/tw_vehicle_models/<directory>/} with the SHA-256 of the
 * APK's {@code catalog.json} (a damaged or missing built-in archive is restored at the
 * next start). For each installed pack it checks {@code pack.json} (readable, same id and
 * version as {@code state.json}), {@code catalog.json} against {@code catalog_sha256} in
 * {@code pack.json}, and every archive against the catalog (a damaged pack archive cannot
 * be restored; the pack has to be installed again). It also lists folders under
 * {@code packs/} that {@code state.json} does not know.
 *
 * <p>Everything runs while holding the installer's lock, so it never sees a pack folder
 * in the middle of an install or removal. Call it off the UI thread.
 */
final class PackInspector {

    private static final String TAG = TwVehicleModelsPlugin.TAG;

    private PackInspector() {
    }

    /** Models and aliases of one catalog. */
    static final class CatalogInfo {
        String version = "?";
        int models, aliases;
    }

    /** One installed pack, as listed in the settings screen. */
    static final class PackInfo {
        String id, title, installedAt, updatedAt;
        int version, order;
        /** Models in its catalog, or -1 when the catalog cannot be read. */
        int models = -1;
        /**
         * The models it overrides now: "category/name" to the previous owner
         * "id@version". The settings screen formats them in the UI language.
         */
        final Map<String, String> overrides = new LinkedHashMap<>();
    }

    /** Check result of one source. */
    static final class SourceCheck {
        String id, version;
        boolean builtin;
        int ok;
        final List<String> missing = new ArrayList<>();
        final List<String> damaged = new ArrayList<>();
        /** pack.json / catalog.json problems (English, for the log and the report). */
        final List<String> problems = new ArrayList<>();

        int issues() {
            return missing.size() + damaged.size() + problems.size();
        }
    }

    /** Result of {@link #check}. */
    static final class Report {
        final List<SourceCheck> sources = new ArrayList<>();
        /** Folders under packs/ that state.json does not list. */
        final List<String> unlisted = new ArrayList<>();

        int issues() {
            int n = unlisted.size();
            for (SourceCheck s : sources)
                n += s.issues();
            return n;
        }
    }

    static CatalogInfo builtinCatalog(PackInstaller installer) {
        CatalogInfo info = new CatalogInfo();
        try {
            JSONObject cat = installer.builtin().readCatalog();
            info.version = installer.builtin().version(cat);
            count(cat, info);
        } catch (Exception e) {
            Log.w(TAG, "Cannot read the built-in catalog", e);
        }
        return info;
    }

    static List<PackInfo> installed(PackInstaller installer) {
        List<PackInfo> list = new ArrayList<>();
        synchronized (installer) {
            PackState state = installer.loadState();
            for (PackState.Pack p : state.inOrder()) {
                PackInfo info = new PackInfo();
                info.id = p.id;
                info.title = p.title;
                info.version = p.version;
                info.order = p.order;
                info.installedAt = p.installedAt;
                info.updatedAt = p.updatedAt;
                try {
                    CatalogInfo c = new CatalogInfo();
                    count(PackModelSource.read(new File(new File(installer.packsDir(), p.id),
                            PackVerifier.CATALOG_JSON)), c);
                    info.models = c.models;
                } catch (Exception e) {
                    Log.w(TAG, "Cannot read the catalog of pack " + p.id, e);
                }
                for (PackState.OverrideRecord o : state.overrides) {
                    if (o.byId.equals(p.id))
                        info.overrides.put(o.key(), o.previousId + "@" + o.previousVersion);
                }
                list.add(info);
            }
        }
        return list;
    }

    static Report check(PackInstaller installer) {
        Report report = new Report();
        synchronized (installer) {
            report.sources.add(checkBuiltin(installer.builtin()));
            PackState state = installer.loadState();
            for (PackState.Pack p : state.inOrder())
                report.sources.add(checkPack(p, new File(installer.packsDir(), p.id)));
            String[] names = IOProviderFactory.list(installer.packsDir());
            for (int i = 0; names != null && i < names.length; i++) {
                String n = names[i];
                if (!n.startsWith(".") && !n.equals(PackInstaller.STATE)
                        && state.find(n) == null
                        && IOProviderFactory.isDirectory(new File(installer.packsDir(), n)))
                    report.unlisted.add(n);
            }
        }
        for (SourceCheck s : report.sources) {
            Log.i(TAG, "Check " + s.id + "@" + s.version + ": " + s.ok + " ok, "
                    + s.missing.size() + " missing, " + s.damaged.size() + " damaged"
                    + (s.problems.isEmpty() ? "" : ", " + s.problems));
        }
        if (!report.unlisted.isEmpty())
            Log.i(TAG, "Check: folders not in " + PackInstaller.STATE + ": "
                    + report.unlisted);
        return report;
    }

    private static SourceCheck checkBuiltin(AssetModelSource builtin) {
        SourceCheck s = new SourceCheck();
        s.id = AssetModelSource.ID;
        s.builtin = true;
        try {
            JSONObject cat = builtin.readCatalog();
            s.version = builtin.version(cat);
            checkArchives(cat, builtin, s);
        } catch (Exception e) {
            s.version = "?";
            s.problems.add("catalog.json: " + e.getMessage());
        }
        return s;
    }

    private static SourceCheck checkPack(PackState.Pack p, File dir) {
        SourceCheck s = new SourceCheck();
        s.id = p.id;
        s.version = String.valueOf(p.version);
        if (!IOProviderFactory.isDirectory(dir)) {
            s.problems.add("folder " + dir.getName() + "/ is missing");
            return s;
        }
        String catalogSha = null;
        try {
            JSONObject pack = PackModelSource.read(new File(dir, PackVerifier.PACK_JSON));
            if (!p.id.equals(pack.optString("id")))
                s.problems.add("pack.json: id is " + pack.optString("id"));
            if (pack.optInt("version", -1) != p.version)
                s.problems.add("pack.json: version " + pack.opt("version") + ", "
                        + PackInstaller.STATE + " has " + p.version);
            catalogSha = pack.optString("catalog_sha256", "");
        } catch (Exception e) {
            s.problems.add("pack.json: cannot read (" + e.getMessage() + ")");
        }
        File catalogFile = new File(dir, PackVerifier.CATALOG_JSON);
        byte[] catalogBytes;
        try (InputStream is = IOProviderFactory.getInputStream(catalogFile)) {
            catalogBytes = FileSystemUtils.read(is);
        } catch (Exception e) {
            s.problems.add("catalog.json: cannot read (" + e.getMessage() + ")");
            return s;
        }
        if (catalogSha != null && !PackVerifier.sha256(catalogBytes).equals(catalogSha))
            s.problems.add("catalog.json: SHA-256 differs from pack.json catalog_sha256");
        try {
            JSONObject cat = new JSONObject(new String(catalogBytes, StandardCharsets.UTF_8));
            checkArchives(cat, new PackModelSource(p.id, dir), s);
        } catch (Exception e) {
            s.problems.add("catalog.json: " + e.getMessage());
        }
        return s;
    }

    /** Compare every archive the catalog lists with its SHA-256. */
    private static void checkArchives(JSONObject catalog, ModelSource source, SourceCheck s)
            throws Exception {
        JSONArray cats = catalog.getJSONArray("categories");
        for (int i = 0; i < cats.length(); i++) {
            JSONObject c = cats.getJSONObject(i);
            String dirName = c.getString("directory");
            File dir = source.modelDir(dirName);
            JSONArray vs = c.getJSONArray("vehicles");
            for (int j = 0; j < vs.length(); j++) {
                JSONObject v = vs.getJSONObject(j);
                String fileName = v.getString("file");
                String label = c.getString("name") + "/" + v.getString("name");
                File f = new File(dir, fileName);
                if (!IOProviderFactory.exists(f) || IOProviderFactory.length(f) == 0) {
                    s.missing.add(label);
                    continue;
                }
                String sha = v.optString("sha256", "");
                if (!sha.isEmpty() && !sha.equalsIgnoreCase(PackRegistry.sha256(f)))
                    s.damaged.add(label);
                else
                    s.ok++;
            }
        }
    }

    private static void count(JSONObject catalog, CatalogInfo info) throws Exception {
        JSONArray cats = catalog.getJSONArray("categories");
        for (int i = 0; i < cats.length(); i++) {
            JSONArray vs = cats.getJSONObject(i).getJSONArray("vehicles");
            info.models += vs.length();
            for (int j = 0; j < vs.length(); j++) {
                JSONArray al = vs.getJSONObject(j).optJSONArray("aliases");
                if (al != null)
                    info.aliases += al.length();
            }
        }
    }
}
