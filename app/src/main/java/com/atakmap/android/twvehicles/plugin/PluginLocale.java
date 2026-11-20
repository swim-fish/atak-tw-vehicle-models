package com.atakmap.android.twvehicles.plugin;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.os.Build;
import android.preference.PreferenceManager;

import com.atakmap.android.maps.MapView;
import com.atakmap.coremap.log.Log;

import java.util.Locale;

/**
 * The language of the plugin's UI: English ({@code res/values}) or Taiwan Traditional
 * Chinese ({@code res/values-zh-rTW}), chosen in the settings screen (key {@link #KEY}).
 *
 * <p>{@link #SYSTEM} follows the device language: any Chinese ({@code zh}, {@code zh-TW},
 * {@code zh-HK}, {@code zh-CN}, {@code zh-Hant}, {@code zh-Hans}, ...) resolves to
 * {@code zh-TW}, anything else to English. No other Chinese variant is ever produced.
 *
 * <p>The choice is applied with {@link Context#createConfigurationContext} on the plugin
 * context, so ATAK's own locale is never changed. Every user-facing plugin string is read
 * from {@link #localized(Context)}; a change shows on the next use, without an ATAK
 * restart. Model data (catalog category and model names) and log messages are not
 * localised.
 */
final class PluginLocale {

    private static final String TAG = TwVehicleModelsPlugin.TAG;

    /** Stored in ATAK's default preferences by the settings screen. */
    static final String KEY = "twvm_ui_language";
    static final String SYSTEM = "system";
    static final String ENGLISH = "en";
    static final String CHINESE = "zh-TW";

    private static final Locale ZH_TW = new Locale("zh", "TW");

    // Set by the settings screen; read from the preferences when null
    private static volatile String choice;

    // Last localised context, reused while the base context and the locale stay the same
    private static Context cachedBase;
    private static Locale cachedLocale;
    private static Context cachedContext;

    private PluginLocale() {
    }

    /** One of {@link #SYSTEM}, {@link #ENGLISH}, {@link #CHINESE}; others become SYSTEM. */
    static String normalise(String value) {
        if (ENGLISH.equals(value) || CHINESE.equals(value))
            return value;
        return SYSTEM;
    }

    /** The settings screen changed or loaded the choice. */
    static void setChoice(String value) {
        choice = normalise(value);
    }

    /** The current choice: the last one set, else the stored one, else SYSTEM. */
    static String choice() {
        String c = choice;
        if (c != null)
            return c;
        c = SYSTEM;
        try {
            // ATAK's default preferences, as written by the settings screen; the plugin's
            // own data directory does not exist in ATAK's process
            MapView mv = MapView.getMapView();
            if (mv != null) {
                SharedPreferences sp = PreferenceManager
                        .getDefaultSharedPreferences(mv.getContext());
                c = normalise(sp.getString(KEY, SYSTEM));
                choice = c;
            }
        } catch (Exception e) {
            Log.w(TAG, "Cannot read the UI language preference", e);
        }
        return c;
    }

    /** The device's primary language. */
    @SuppressWarnings("deprecation")
    static Locale systemLocale() {
        try {
            Configuration cfg = Resources.getSystem().getConfiguration();
            Locale l = Build.VERSION.SDK_INT >= Build.VERSION_CODES.N
                    ? cfg.getLocales().get(0)
                    : cfg.locale;
            if (l != null)
                return l;
        } catch (Exception ignored) {
        }
        return Locale.getDefault();
    }

    /** Any Chinese locale. */
    static boolean isChinese(Locale l) {
        return l != null && "zh".equals(l.getLanguage());
    }

    /** The locale whose strings are shown: English or zh-TW, nothing else. */
    static Locale resolve(String choice, Locale system) {
        if (ENGLISH.equals(choice))
            return Locale.ENGLISH;
        if (CHINESE.equals(choice))
            return ZH_TW;
        return isChinese(system) ? ZH_TW : Locale.ENGLISH;
    }

    /** The plugin context, localised to the current choice. */
    static Context localized(Context plugin) {
        return localized(plugin, choice());
    }

    /** The plugin context, localised to {@code choice}. */
    static synchronized Context localized(Context plugin, String choice) {
        if (plugin == null)
            return null;
        Locale target = resolve(normalise(choice), systemLocale());
        if (plugin == cachedBase && target.equals(cachedLocale) && cachedContext != null)
            return cachedContext;
        try {
            Configuration cfg = new Configuration(plugin.getResources().getConfiguration());
            cfg.setLocale(target);
            Context c = plugin.createConfigurationContext(cfg);
            cachedBase = plugin;
            cachedLocale = target;
            cachedContext = c;
            return c;
        } catch (Exception e) {
            Log.w(TAG, "Cannot localise the plugin context to " + target, e);
            return plugin;
        }
    }
}
