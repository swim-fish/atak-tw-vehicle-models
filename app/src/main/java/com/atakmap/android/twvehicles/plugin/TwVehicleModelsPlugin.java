package com.atakmap.android.twvehicles.plugin;

import android.content.Context;
import android.graphics.drawable.Drawable;

import com.atak.plugins.impl.PluginContextProvider;
import com.atakmap.app.preferences.ToolsPreferenceFragment;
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
 *
 * <p>The plugin has no toolbar action. Its only screen is an entry under ATAK Settings &gt;
 * Tool Preferences ({@link TwVehicleModelsPreferenceFragment}), registered with
 * {@link ToolsPreferenceFragment#register} in {@link #onStart()} and removed in
 * {@link #onStop()}. ATAK has no {@code gov.tak.api} counterpart for tool preferences, so
 * the plugin uses the same static registry that MapComponent-based plugins use.
 *
 * <p>UI texts are English or Taiwan Traditional Chinese, chosen in the settings screen
 * ({@link PluginLocale}); the entry is registered again when the choice changes.
 */
public class TwVehicleModelsPlugin implements IPlugin,
        TwVehicleModelsPreferenceFragment.Host {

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
        registerPreferences();
    }

    @Override
    public void onStop() {
        try {
            ToolsPreferenceFragment.unregister(TwVehicleModelsPreferenceFragment.PREF_KEY);
        } catch (Exception e) {
            Log.w(TAG, "Failed to remove the settings entry", e);
        }
        TwVehicleModelsPreferenceFragment.clearHost();
        if (imports != null) {
            imports.stop();
            imports = null;
        }
        registry.unregisterAll();
        installer = null;
    }

    @Override
    public PackInstaller installer() {
        return installer;
    }

    @Override
    public PackImportController imports() {
        return imports;
    }

    /**
     * The UI language changed in the settings screen (UI thread): register the settings
     * entry again so its title follows. {@link ToolsPreferenceFragment#register} replaces
     * the entry with the same key, and Specific Tool Preferences lists the entries again
     * in its onResume, so the new title shows when the user goes back to that list.
     */
    @Override
    public void languageChanged() {
        if (installer != null && imports != null)
            registerPreferences();
    }

    /** Add the settings entry under Tool Preferences, titled in the chosen UI language. */
    private void registerPreferences() {
        try {
            Context text = PluginLocale.localized(pluginContext);
            Drawable icon = pluginContext.getDrawable(R.drawable.ic_launcher);
            ToolsPreferenceFragment.register(new ToolsPreferenceFragment.ToolPreference(
                    text.getString(R.string.pref_screen_title),
                    text.getString(R.string.pref_screen_summary),
                    TwVehicleModelsPreferenceFragment.PREF_KEY, icon,
                    new TwVehicleModelsPreferenceFragment(pluginContext, this)));
        } catch (Exception e) {
            Log.e(TAG, "Failed to add the settings entry", e);
        }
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
