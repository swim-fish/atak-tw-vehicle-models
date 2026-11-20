package com.atakmap.android.twvehicles.plugin;

import com.atakmap.coremap.filesystem.FileSystemUtils;
import com.atakmap.coremap.io.IOProviderFactory;
import com.atakmap.coremap.log.Log;

import org.json.JSONObject;

import java.io.File;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

/**
 * An installed model pack: {@code atak/tools/tw_vehicle_models/packs/<id>/} with the
 * {@code pack.json}, {@code catalog.json} and model archives that {@link PackInstaller}
 * extracted from the {@code .twvm}.
 *
 * <p>The archives are the installed files themselves; the {@code .twvm} is not kept. An
 * archive that ATAK deleted (it deletes a model file it fails to load) or that no longer
 * matches the catalog cannot be restored, so that model is skipped until the pack is
 * installed again; an earlier source's model of the same category/name, if any, stays
 * registered instead.
 */
final class PackModelSource implements ModelSource {

    private static final String TAG = TwVehicleModelsPlugin.TAG;

    private final String id;
    private final File dir;
    private String packVersion = "?";

    PackModelSource(String id, File dir) {
        this.id = id;
        this.dir = dir;
    }

    @Override
    public String id() {
        return id;
    }

    @Override
    public boolean open() {
        try {
            JSONObject pack = read(new File(dir, PackVerifier.PACK_JSON));
            if (!id.equals(pack.optString("id"))) {
                Log.e(TAG, "Skipping pack folder " + dir + ": pack.json id is "
                        + pack.optString("id"));
                return false;
            }
            packVersion = String.valueOf(pack.getInt("version"));
            return true;
        } catch (Exception e) {
            Log.e(TAG, "Skipping pack " + id + ": cannot read " + dir, e);
            return false;
        }
    }

    @Override
    public JSONObject readCatalog() throws Exception {
        return read(new File(dir, PackVerifier.CATALOG_JSON));
    }

    @Override
    public String version(JSONObject catalog) {
        return packVersion;
    }

    @Override
    public File modelDir(String directory) {
        return new File(dir, directory);
    }

    @Override
    public boolean restore(String directory, String fileName, File dst) {
        Log.e(TAG, "Pack " + id + "@" + packVersion + ": " + directory + "/" + fileName
                + " is missing or damaged; install the pack again");
        return false;
    }

    @Override
    public String location(String directory, String fileName) {
        return new File(modelDir(directory), fileName).getPath();
    }

    @Override
    public void applied(String catalogVersion) {
    }

    static JSONObject read(File f) throws Exception {
        try (InputStream is = IOProviderFactory.getInputStream(f)) {
            return new JSONObject(new String(FileSystemUtils.read(is),
                    StandardCharsets.UTF_8));
        }
    }
}
