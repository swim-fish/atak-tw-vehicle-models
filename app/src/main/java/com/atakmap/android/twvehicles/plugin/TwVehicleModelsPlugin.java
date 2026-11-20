package com.atakmap.android.twvehicles.plugin;

import android.content.Context;

import com.atak.plugins.impl.PluginContextProvider;
import com.atakmap.coremap.log.Log;

import gov.tak.api.plugin.IPlugin;
import gov.tak.api.plugin.IServiceController;

/**
 * Registers the bundled vehicle models, and the installed model packs, with the ATAK
 * Vehicle Models palette.
 *
 * <p>Models ship in the plugin APK under {@code assets/tw_vehicle_models/}. ATAK loads vehicle
 * models from regular files, so every archive is extracted to
 * {@code atak/tools/tw_vehicle_models/} first. ATAK deletes a model file it fails to load, so a
 * missing archive is restored on the next start.
 *
 * <p>Updates are incremental: an archive is extracted again, and its cached palette icon
 * deleted, only when its SHA-256 differs from the catalog's. Archives and icons the catalog
 * no longer lists are removed. {@link PackRegistry} does this for each {@link ModelSource};
 * the APK assets are the source {@code builtin} ({@link AssetModelSource}), installed packs
 * under {@code packs/} follow in install order ({@link PackModelSource}), and a later
 * source overrides a model of the same category/name.
 *
 * <p>On start: recover from an interrupted install, register {@code builtin} and the
 * packs, then offer the packs dropped into {@code import/} ({@link PackImportController}).
 */
public class TwVehicleModelsPlugin implements IPlugin {

    static final String TAG = "TwVehicleModelsPlugin";

    private final Context pluginContext;
    private final PackRegistry registry = new PackRegistry();
    private PackInstaller installer;
    private PackImportController imports;

    public TwVehicleModelsPlugin(IServiceController serviceController) {
        PluginContextProvider provider = serviceController
                .getService(PluginContextProvider.class);
        pluginContext = provider != null ? provider.getPluginContext() : null;
    }

    /** X.Y.Z of this plugin, compared with a pack's {@code min_plugin}. */
    static String pluginVersion() {
        String v = PackVerifier.pluginVersion(BuildConfig.VERSION_NAME);
        return v != null ? v : "0.0.0";
    }

    @Override
    public void onStart() {
        if (pluginContext == null) {
            Log.e(TAG, "No plugin context; vehicle models were not registered");
            return;
        }
        try {
            installer = new PackInstaller(new AssetModelSource(pluginContext.getAssets()),
                    pluginVersion());
            installer.recover();
            register();
        } catch (Exception e) {
            Log.e(TAG, "Failed to register vehicle models", e);
            return;
        }
        imports = new PackImportController(pluginContext, installer, this::reregister);
        imports.start();
    }

    @Override
    public void onStop() {
        if (imports != null) {
            imports.stop();
            imports = null;
        }
        registry.unregisterAll();
        installer = null;
    }

    /** Register builtin and the installed packs, and record the overrides applied. */
    private void register() {
        PackState state = installer.loadState();
        installer.saveRegistration(registry.registerAll(installer.sources(), state.registered));
    }

    /**
     * After a pack was installed: register everything again (UI thread). The registry
     * applies only the difference, so names whose model did not change stay registered
     * and a changed name is never missing from ATAK's cache.
     */
    private void reregister() {
        if (installer == null)
            return;
        try {
            register();
            // S6 hooks in here: rebind map items whose category/name changed owner
            // (VehicleModel.setVehicleInfo with the newly registered info; plan V6).
            // Until then, items already on the map keep their old model until ATAK
            // restarts or a new CoT for them arrives.
        } catch (Exception e) {
            Log.e(TAG, "Failed to register vehicle models again", e);
        }
    }
}
