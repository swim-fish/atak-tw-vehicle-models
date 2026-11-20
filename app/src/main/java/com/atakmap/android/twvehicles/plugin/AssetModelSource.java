package com.atakmap.android.twvehicles.plugin;

import android.content.res.AssetManager;

import com.atakmap.coremap.filesystem.FileSystemUtils;
import com.atakmap.coremap.io.IOProviderFactory;
import com.atakmap.coremap.log.Log;

import org.json.JSONObject;

import java.io.File;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

/**
 * The models shipped in the plugin APK under {@code assets/tw_vehicle_models/}.
 *
 * <p>ATAK loads vehicle models from regular files, so the archives are extracted to
 * {@code atak/tools/tw_vehicle_models/<directory>/}. The applied catalog version is
 * written to {@code version.txt} there.
 */
final class AssetModelSource implements ModelSource {

    static final String ID = "builtin";

    private static final String TAG = TwVehicleModelsPlugin.TAG;
    private static final String ASSET_DIR = "tw_vehicle_models";
    private static final String CATALOG = "catalog.json";
    private static final String VERSION_FILE = "version.txt";

    private final AssetManager assets;
    private final File root;

    AssetModelSource(AssetManager assets) {
        this.assets = assets;
        this.root = FileSystemUtils.getItem("tools/" + ASSET_DIR);
    }

    @Override
    public String id() {
        return ID;
    }

    @Override
    public boolean open() {
        if (!IOProviderFactory.exists(root) && !IOProviderFactory.mkdirs(root)) {
            Log.e(TAG, "Failed to create " + root);
            return false;
        }
        return true;
    }

    @Override
    public JSONObject readCatalog() throws Exception {
        try (InputStream is = assets.open(ASSET_DIR + "/" + CATALOG)) {
            return new JSONObject(new String(FileSystemUtils.read(is),
                    StandardCharsets.UTF_8));
        }
    }

    @Override
    public String version(JSONObject catalog) {
        return String.valueOf(catalog.optInt("version"));
    }

    /** {@code atak/tools/tw_vehicle_models/}, which also holds {@code packs/}. */
    File root() {
        return root;
    }

    @Override
    public File modelDir(String directory) {
        return new File(root, directory);
    }

    @Override
    public String location(String directory, String fileName) {
        return ASSET_DIR + "/" + directory + "/" + fileName;
    }

    @Override
    public boolean restore(String directory, String fileName, File dst) {
        String asset = location(directory, fileName);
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

    @Override
    public void applied(String catalogVersion) {
        File versionFile = new File(root, VERSION_FILE);
        if (!catalogVersion.equals(readText(versionFile)))
            writeText(versionFile, catalogVersion);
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
