package com.atakmap.android.twvehicles.plugin;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.preference.Preference;
import android.preference.PreferenceCategory;
import android.preference.PreferenceManager;
import android.text.InputType;
import android.text.TextUtils;
import android.widget.EditText;
import android.widget.Toast;

import com.atakmap.android.gui.ImportFileBrowserDialog;
import com.atakmap.android.preference.PluginPreferenceFragment;
import com.atakmap.android.util.ATAKConstants;
import com.atakmap.coremap.log.Log;

import java.io.File;
import java.text.DateFormat;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;

/**
 * The plugin's settings screen, under ATAK Settings &gt; Tool Preferences (the plugin has
 * no toolbar action).
 *
 * <ul>
 * <li>Language: System default, English or 中文（臺灣） ({@link PluginLocale}). Every text
 * on this screen is read from the plugin context localised to that choice; a change
 * relabels the screen at once and registers the Tool Preferences entry again.</li>
 * <li>Versions: plugin, built-in catalog (version, models, aliases), ATAK API the plugin
 * was built for and the running ATAK.</li>
 * <li>Import / Update: pick a {@code .twvm} with ATAK's file browser. The file is copied
 * into {@code import/} and goes through the folder-drop flow of
 * {@link PackImportController}: the same rules, version check and
 * {@link PackConfirmDialog}. Update is the same action; a higher version of an installed
 * id is an upgrade, as for any import.</li>
 * <li>Rescan import folder: process files dropped into {@code import/} without a
 * restart.</li>
 * <li>Check: {@link PackInspector#check}, read-only.</li>
 * <li>Installed packs from {@code packs/state.json}; tapping one shows its details and
 * offers Remove ({@link PackImportController#removePack}, S9). The list is read again
 * after an install, rejection or cancel ({@link PackImportController#setOnPacksChanged}).</li>
 * <li>A download URL, only stored (ATAK preferences) and checked to be http(s); this
 * version downloads nothing.</li>
 * </ul>
 *
 * <p>The language and the URL rows are plain Preferences with their own dialogs on the
 * Activity: a DialogPreference inflated with the plugin context has no window token.
 *
 * <p>All file work runs on the import controller's worker thread; results come back on
 * the UI thread and are dropped when the screen is gone.
 */
public class TwVehicleModelsPreferenceFragment extends PluginPreferenceFragment {

    private static final String TAG = TwVehicleModelsPlugin.TAG;

    /** Key of the Tool Preferences entry. */
    static final String PREF_KEY = "twvm_tool_preferences";
    /** Stored download URL (ATAK default preferences). Nothing reads it yet. */
    static final String KEY_DOWNLOAD_URL = "twvm_download_url";

    private static final String KEY_LANGUAGE_HEADER = "twvm_language_header";
    private static final String KEY_VERSIONS_HEADER = "twvm_versions_header";
    private static final String KEY_PACKS_HEADER = "twvm_packs_header";
    private static final String KEY_DOWNLOAD_HEADER = "twvm_download_header";
    private static final String KEY_PLUGIN = "twvm_version_plugin";
    private static final String KEY_CATALOG = "twvm_version_catalog";
    private static final String KEY_ATAK = "twvm_version_atak";
    private static final String KEY_IMPORT = "twvm_import";
    private static final String KEY_UPDATE = "twvm_update";
    private static final String KEY_RESCAN = "twvm_rescan";
    private static final String KEY_CHECK = "twvm_check";
    private static final String KEY_INSTALLED = "twvm_installed_header";
    private static final String EXTENSION = "twvm";
    private static final int MAX_LISTED = 10;

    /** Language choices, in the order of the dialog. */
    private static final String[] LANGUAGES = {
            PluginLocale.SYSTEM, PluginLocale.ENGLISH, PluginLocale.CHINESE
    };

    /** What the screen needs from the running plugin. */
    interface Host {
        /** Null while the plugin is not started. */
        PackInstaller installer();

        /** Null while the plugin is not started. */
        PackImportController imports();

        /** The UI language changed; UI thread. */
        void languageChanged();
    }

    // ATAK may re-create the fragment with the no-argument constructor, so the plugin
    // context and the host are kept statically (as in other ATAK plugins)
    @SuppressLint("StaticFieldLeak")
    private static Context pluginContext;
    private static volatile Host host;

    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Runnable packsChanged = () -> {
        if (isAdded())
            refresh();
    };
    private boolean visible;
    // Result of the last check, formatted in the current language when shown
    private boolean checked;
    private int lastCheckOk, lastCheckIssues;

    public TwVehicleModelsPreferenceFragment() {
        super(pluginContext, R.xml.twvm_preferences);
    }

    @SuppressLint("ValidFragment")
    TwVehicleModelsPreferenceFragment(Context plugin, Host h) {
        super(init(plugin, h), R.xml.twvm_preferences);
    }

    private static Context init(Context plugin, Host h) {
        pluginContext = plugin;
        host = h;
        return plugin;
    }

    /** The plugin stopped: actions report that they are unavailable. */
    static void clearHost() {
        host = null;
    }

    @Override
    public String getSubTitle() {
        return getSubTitle("Tool Preferences", text().getString(R.string.pref_screen_title));
    }

    @Override
    public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // The stored choice is authoritative for this process from here on
        PluginLocale.setChoice(prefs() != null
                ? prefs().getString(PluginLocale.KEY, PluginLocale.SYSTEM)
                : PluginLocale.choice());
        click(PluginLocale.KEY, this::chooseLanguage);
        click(KEY_IMPORT, () -> pick(R.string.pref_picker_import_title));
        click(KEY_UPDATE, () -> pick(R.string.pref_picker_update_title));
        click(KEY_RESCAN, this::rescan);
        click(KEY_CHECK, this::check);
        click(KEY_DOWNLOAD_URL, this::editUrl);
        applyTexts();
    }

    @Override
    public void onResume() {
        super.onResume();
        visible = true;
        PackImportController imports = imports();
        if (imports != null) {
            if (getActivity() != null)
                imports.setDialogHost(getActivity());
            imports.setOnPacksChanged(packsChanged);
        }
        applyTexts();
        refresh();
    }

    @Override
    public void onPause() {
        visible = false;
        super.onPause();
    }

    @Override
    public void onDestroy() {
        PackImportController imports = imports();
        if (imports != null) {
            imports.clearOnPacksChanged(packsChanged);
            if (getActivity() != null)
                imports.releaseDialogHost(getActivity());
        }
        super.onDestroy();
    }

    // ---- language -----------------------------------------------------------------------

    /** The plugin context in the chosen UI language. */
    private static Context text() {
        return PluginLocale.localized(pluginContext);
    }

    private void chooseLanguage() {
        Activity a = getActivity();
        if (a == null)
            return;
        Context c = text();
        String current = PluginLocale.choice();
        int checkedItem = Math.max(0, Arrays.asList(LANGUAGES).indexOf(current));
        CharSequence[] labels = {
                c.getString(R.string.pref_language_system),
                c.getString(R.string.pref_language_english),
                c.getString(R.string.pref_language_chinese)
        };
        new AlertDialog.Builder(a)
                .setTitle(c.getString(R.string.pref_language_title))
                .setSingleChoiceItems(labels, checkedItem, (d, which) -> {
                    d.dismiss();
                    setLanguage(LANGUAGES[which]);
                })
                .setNegativeButton(c.getString(R.string.pack_cancel), null)
                .show();
    }

    private void setLanguage(String value) {
        String v = PluginLocale.normalise(value);
        if (v.equals(PluginLocale.choice()))
            return;
        SharedPreferences sp = prefs();
        if (sp != null)
            sp.edit().putString(PluginLocale.KEY, v).apply();
        PluginLocale.setChoice(v);
        Log.i(TAG, "UI language set to " + v);
        applyTexts();
        refresh();
        Host h = host;
        if (h != null)
            h.languageChanged();
    }

    /** Language row summary: the choice, and for System default the language in use. */
    private String languageSummary(Context c) {
        String choice = PluginLocale.choice();
        if (PluginLocale.ENGLISH.equals(choice))
            return c.getString(R.string.pref_language_english);
        if (PluginLocale.CHINESE.equals(choice))
            return c.getString(R.string.pref_language_chinese);
        boolean zh = PluginLocale.isChinese(PluginLocale.systemLocale());
        return c.getString(R.string.pref_language_system_summary, c.getString(zh
                ? R.string.pref_language_chinese
                : R.string.pref_language_english));
    }

    /** Set every static title and summary from the localised context. */
    private void applyTexts() {
        Context c = text();
        if (c == null)
            return;
        label(KEY_LANGUAGE_HEADER, c.getString(R.string.pref_language_header), null);
        label(PluginLocale.KEY, c.getString(R.string.pref_language_title),
                languageSummary(c));

        label(KEY_VERSIONS_HEADER, c.getString(R.string.pref_versions_header), null);
        label(KEY_PLUGIN, c.getString(R.string.pref_version_plugin_title),
                c.getString(R.string.pref_version_plugin_summary,
                        TwVehicleModelsPlugin.pluginVersion(), BuildConfig.VERSION_NAME));
        label(KEY_CATALOG, c.getString(R.string.pref_version_catalog_title), null);
        label(KEY_ATAK, c.getString(R.string.pref_version_atak_title),
                c.getString(R.string.pref_version_atak_summary, BuildConfig.ATAK_VERSION,
                        atakVersion()));

        label(KEY_PACKS_HEADER, c.getString(R.string.pref_packs_header), null);
        label(KEY_IMPORT, c.getString(R.string.pref_import_title),
                c.getString(R.string.pref_import_summary));
        label(KEY_UPDATE, c.getString(R.string.pref_update_title),
                c.getString(R.string.pref_update_summary));
        label(KEY_RESCAN, c.getString(R.string.pref_rescan_title),
                c.getString(R.string.pref_rescan_summary));
        Preference check = findPreference(KEY_CHECK);
        boolean running = check != null && !check.isEnabled();
        label(KEY_CHECK, c.getString(R.string.pref_check_title), running
                ? c.getString(R.string.pref_check_running)
                : lastCheck(c));

        label(KEY_INSTALLED, c.getString(R.string.pref_installed_header), null);

        label(KEY_DOWNLOAD_HEADER, c.getString(R.string.pref_download_header), null);
        label(KEY_DOWNLOAD_URL, c.getString(R.string.pref_download_url_title), null);
        showUrl(storedUrl());
    }

    // ---- versions and installed packs ---------------------------------------------------

    /** Read the catalog and the installed packs on the worker, then show them. */
    private void refresh() {
        PackInstaller installer = installer();
        PackImportController imports = imports();
        if (installer == null || imports == null) {
            setSummary(KEY_CATALOG, text().getString(R.string.pref_unavailable));
            return;
        }
        setSummary(KEY_CATALOG, text().getString(R.string.pref_loading));
        imports.execute(() -> {
            PackInspector.CatalogInfo cat = PackInspector.builtinCatalog(installer);
            List<PackInspector.PackInfo> packs = PackInspector.installed(installer);
            ui.post(() -> {
                if (!isAdded())
                    return;
                setSummary(KEY_CATALOG, text().getString(
                        R.string.pref_version_catalog_summary, cat.version, cat.models,
                        cat.aliases));
                showInstalled(packs);
            });
        });
    }

    private void showInstalled(List<PackInspector.PackInfo> packs) {
        Preference p = findPreference(KEY_INSTALLED);
        if (!(p instanceof PreferenceCategory))
            return;
        Context c = text();
        PreferenceCategory cat = (PreferenceCategory) p;
        cat.removeAll();
        if (packs.isEmpty()) {
            Preference none = item();
            none.setTitle(c.getString(R.string.pref_installed_none));
            none.setSelectable(false);
            cat.addPreference(none);
            return;
        }
        for (PackInspector.PackInfo info : packs) {
            Preference item = item();
            item.setKey("twvm_pack_" + info.id);
            item.setTitle(info.title);
            String models = info.models < 0
                    ? c.getString(R.string.pref_installed_models_unknown)
                    : c.getString(R.string.pref_installed_models, info.models,
                            info.overrides.size());
            item.setSummary(c.getString(R.string.pref_installed_item_summary,
                    info.id, info.version, info.order, models));
            item.setOnPreferenceClickListener(x -> {
                showPack(info);
                return true;
            });
            cat.addPreference(item);
        }
    }

    private Preference item() {
        Preference p = new Preference(pluginContext);
        p.setLayoutResource(R.layout.pref_item);
        p.setPersistent(false);
        return p;
    }

    private void showPack(PackInspector.PackInfo info) {
        Activity a = getActivity();
        if (a == null)
            return;
        Context c = text();
        Locale locale = PluginLocale.resolve(PluginLocale.choice(),
                PluginLocale.systemLocale());
        StringBuilder sb = new StringBuilder();
        sb.append(c.getString(R.string.pref_pack_detail, info.id, info.version,
                info.order, info.models < 0 ? "?" : String.valueOf(info.models),
                localTime(info.installedAt, locale), localTime(info.updatedAt, locale)));
        sb.append("\n\n");
        if (info.overrides.isEmpty()) {
            sb.append(c.getString(R.string.pref_pack_no_overrides));
        } else {
            sb.append(c.getString(R.string.pref_pack_overrides_header,
                    info.overrides.size()));
            List<String> items = new ArrayList<>();
            for (Map.Entry<String, String> e : info.overrides.entrySet())
                items.add(c.getString(R.string.pref_pack_override_item, e.getKey(),
                        PackConfirmDialog.owner(c, e.getValue())));
            appendList(c, sb, items);
        }
        new AlertDialog.Builder(a)
                .setTitle(info.title)
                .setMessage(sb)
                .setNegativeButton(c.getString(R.string.pref_pack_remove),
                        (d, w) -> confirmRemove(info))
                .setPositiveButton(c.getString(R.string.pref_close), null)
                .show();
    }

    private void confirmRemove(PackInspector.PackInfo info) {
        Activity a = getActivity();
        if (a == null)
            return;
        Context c = text();
        new AlertDialog.Builder(a)
                .setTitle(c.getString(R.string.pref_remove_title))
                .setMessage(c.getString(R.string.pref_remove_message, info.title,
                        info.id, info.version))
                .setPositiveButton(c.getString(R.string.pref_pack_remove),
                        (d, w) -> remove(info))
                .setNegativeButton(c.getString(R.string.pack_cancel), null)
                .show();
    }

    private void remove(PackInspector.PackInfo info) {
        PackImportController imports = imports();
        if (imports == null) {
            toast(text().getString(R.string.pref_unavailable));
            return;
        }
        imports.removePack(info.id, (ok, error) -> {
            toast(Boolean.TRUE.equals(ok)
                    ? text().getString(R.string.pref_removed, info.id)
                    : text().getString(R.string.pref_remove_failed, info.id, error));
            if (isAdded())
                refresh();
        });
    }

    /**
     * state.json time ("2026-11-20T06:02:36Z", UTC) as local date and time in the UI
     * language; the stored text when it cannot be parsed.
     */
    static String localTime(String iso, Locale locale) {
        if (TextUtils.isEmpty(iso))
            return "?";
        try {
            SimpleDateFormat in = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'",
                    Locale.ROOT);
            in.setTimeZone(TimeZone.getTimeZone("UTC"));
            Date d = in.parse(iso);
            if (d == null)
                return iso;
            DateFormat out = DateFormat.getDateTimeInstance(DateFormat.MEDIUM,
                    DateFormat.SHORT, locale != null ? locale : Locale.getDefault());
            out.setTimeZone(TimeZone.getDefault());
            return out.format(d);
        } catch (Exception e) {
            return iso;
        }
    }

    // ---- import / update / rescan -------------------------------------------------------

    private void pick(int titleRes) {
        Activity a = getActivity();
        PackImportController imports = imports();
        if (a == null || imports == null) {
            toast(text().getString(R.string.pref_unavailable));
            return;
        }
        ImportFileBrowserDialog dialog = new ImportFileBrowserDialog(a);
        dialog.setTitle(text().getString(titleRes));
        dialog.setExtensionTypes(EXTENSION);
        File downloads = Environment.getExternalStoragePublicDirectory(
                Environment.DIRECTORY_DOWNLOADS);
        if (downloads != null && downloads.isDirectory())
            dialog.setStartDirectory(downloads);
        dialog.setOnDismissListener(new ImportFileBrowserDialog.DialogDismissed() {
            @Override
            public void onFileSelected(File file) {
                if (file == null)
                    return;
                Log.i(TAG, "Settings: picked " + file);
                imports.importFile(file, (copied, error) -> toast(copied != null
                        ? text().getString(R.string.pref_import_queued, file.getName())
                        : text().getString(R.string.pref_import_failed, file.getName(),
                                error)));
            }

            @Override
            public void onDialogClosed() {
            }
        });
        dialog.show();
    }

    private void rescan() {
        PackImportController imports = imports();
        if (imports == null) {
            toast(text().getString(R.string.pref_unavailable));
            return;
        }
        imports.rescan((n, error) -> toast(n != null && n > 0
                ? text().getString(R.string.pref_rescan_result, n)
                : text().getString(R.string.pref_rescan_none)));
    }

    // ---- check --------------------------------------------------------------------------

    private void check() {
        PackInstaller installer = installer();
        PackImportController imports = imports();
        if (installer == null || imports == null) {
            toast(text().getString(R.string.pref_unavailable));
            return;
        }
        Preference p = findPreference(KEY_CHECK);
        if (p != null) {
            p.setSummary(text().getString(R.string.pref_check_running));
            p.setEnabled(false);
        }
        imports.execute(() -> {
            PackInspector.Report report = PackInspector.check(installer);
            ui.post(() -> {
                int ok = 0;
                for (PackInspector.SourceCheck s : report.sources)
                    ok += s.ok;
                checked = true;
                lastCheckOk = ok;
                lastCheckIssues = report.issues();
                if (!isAdded())
                    return;
                Preference c = findPreference(KEY_CHECK);
                if (c != null) {
                    c.setEnabled(true);
                    c.setSummary(lastCheck(text()));
                }
                showReport(report, ok);
            });
        });
    }

    /** Summary of the check row: the last result, or the description before any check. */
    private String lastCheck(Context c) {
        if (!checked)
            return c.getString(R.string.pref_check_summary);
        return lastCheckIssues == 0
                ? c.getString(R.string.pref_check_last_ok, lastCheckOk)
                : c.getString(R.string.pref_check_last_issues, lastCheckIssues);
    }

    private void showReport(PackInspector.Report report, int ok) {
        Activity a = getActivity();
        if (a == null || !visible)
            return;
        Context c = text();
        StringBuilder sb = new StringBuilder();
        sb.append(report.issues() == 0
                ? c.getString(R.string.check_ok_all, ok)
                : c.getString(R.string.check_issues, report.issues()));
        for (PackInspector.SourceCheck s : report.sources) {
            sb.append("\n\n");
            sb.append(s.builtin
                    ? c.getString(R.string.check_source_builtin, s.version, s.ok)
                    : c.getString(R.string.check_source_pack, s.id, s.version, s.ok));
            if (!s.missing.isEmpty()) {
                sb.append('\n').append(c.getString(R.string.check_missing,
                        s.missing.size()));
                appendList(c, sb, s.missing);
            }
            if (!s.damaged.isEmpty()) {
                sb.append('\n').append(c.getString(R.string.check_damaged,
                        s.damaged.size()));
                appendList(c, sb, s.damaged);
            }
            if (!s.problems.isEmpty()) {
                // English, as PackVerifier and tools/verify_pack.py write them
                sb.append('\n').append(c.getString(R.string.check_problems));
                appendList(c, sb, s.problems);
            }
            if (s.issues() > 0)
                sb.append('\n').append(c.getString(s.builtin
                        ? R.string.check_builtin_hint
                        : R.string.check_pack_hint));
        }
        if (!report.unlisted.isEmpty()) {
            sb.append("\n\n").append(c.getString(R.string.check_unlisted,
                    report.unlisted.size(),
                    TextUtils.join(c.getString(R.string.list_separator), report.unlisted)));
        }
        new AlertDialog.Builder(a)
                .setTitle(c.getString(R.string.check_title))
                .setMessage(sb)
                .setPositiveButton(c.getString(R.string.pref_close), null)
                .show();
    }

    // ---- download URL -------------------------------------------------------------------

    /** True for an absolute http or https URL with a host. */
    static boolean isHttpUrl(String s) {
        try {
            Uri u = Uri.parse(s);
            String scheme = u.getScheme();
            return scheme != null
                    && ("http".equals(scheme.toLowerCase(Locale.ROOT))
                            || "https".equals(scheme.toLowerCase(Locale.ROOT)))
                    && !TextUtils.isEmpty(u.getHost()) && !s.contains(" ");
        } catch (Exception e) {
            return false;
        }
    }

    private String storedUrl() {
        SharedPreferences sp = prefs();
        String url = sp != null ? sp.getString(KEY_DOWNLOAD_URL, "") : "";
        return url != null ? url : "";
    }

    /** Edit the URL in a dialog on the Activity; empty clears it. */
    private void editUrl() {
        Activity a = getActivity();
        if (a == null)
            return;
        Context c = text();
        EditText input = new EditText(a);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setSingleLine(true);
        input.setHint("https://");
        String current = storedUrl();
        input.setText(current);
        input.setSelection(current.length());
        AlertDialog d = new AlertDialog.Builder(a)
                .setTitle(c.getString(R.string.pref_download_url_title))
                .setMessage(c.getString(R.string.pref_download_url_dialog))
                .setView(input)
                .setPositiveButton(c.getString(R.string.pref_download_url_save), null)
                .setNegativeButton(c.getString(R.string.pack_cancel), null)
                .create();
        d.setOnShowListener(x -> d.getButton(AlertDialog.BUTTON_POSITIVE)
                .setOnClickListener(v -> {
                    String url = input.getText() == null ? ""
                            : input.getText().toString().trim();
                    if (!url.isEmpty() && !isHttpUrl(url)) {
                        // Keep the dialog open so the URL can be corrected
                        toast(text().getString(R.string.pref_download_url_invalid));
                        return;
                    }
                    SharedPreferences sp = prefs();
                    if (sp != null)
                        sp.edit().putString(KEY_DOWNLOAD_URL, url).apply();
                    showUrl(url);
                    d.dismiss();
                }));
        d.show();
    }

    private void showUrl(String url) {
        Context c = text();
        setSummary(KEY_DOWNLOAD_URL, TextUtils.isEmpty(url)
                ? c.getString(R.string.pref_download_url_summary)
                : c.getString(R.string.pref_download_url_set, url));
    }

    // ---- helpers ------------------------------------------------------------------------

    private static PackInstaller installer() {
        Host h = host;
        return h != null ? h.installer() : null;
    }

    private static PackImportController imports() {
        Host h = host;
        return h != null ? h.imports() : null;
    }

    /** ATAK's default preferences, where this screen stores its values. */
    private SharedPreferences prefs() {
        try {
            PreferenceManager pm = getPreferenceManager();
            if (pm != null && pm.getSharedPreferences() != null)
                return pm.getSharedPreferences();
            Activity a = getActivity();
            if (a != null)
                return PreferenceManager.getDefaultSharedPreferences(a);
        } catch (Exception e) {
            Log.w(TAG, "No preferences", e);
        }
        return null;
    }

    private void click(String key, Runnable action) {
        Preference p = findPreference(key);
        if (p != null) {
            p.setOnPreferenceClickListener(x -> {
                try {
                    action.run();
                } catch (Exception e) {
                    Log.e(TAG, "Settings action " + key + " failed", e);
                }
                return true;
            });
        }
    }

    private void label(String key, CharSequence title, CharSequence summary) {
        Preference p = findPreference(key);
        if (p == null)
            return;
        p.setTitle(title);
        if (summary != null)
            p.setSummary(summary);
    }

    private void setSummary(String key, CharSequence summary) {
        Preference p = findPreference(key);
        if (p != null)
            p.setSummary(summary);
    }

    private void toast(String msg) {
        Activity a = getActivity();
        Context c = a != null ? a : pluginContext;
        if (c != null)
            Toast.makeText(c, msg, Toast.LENGTH_LONG).show();
    }

    private void appendList(Context c, StringBuilder sb, List<String> items) {
        int n = 0;
        for (String s : items) {
            if (n++ == MAX_LISTED) {
                sb.append("\n  ").append(c.getString(R.string.pack_more, items.size()));
                break;
            }
            sb.append("\n  • ").append(s);
        }
    }

    private static String atakVersion() {
        try {
            String v = ATAKConstants.getFullVersionName();
            if (TextUtils.isEmpty(v)) {
                v = ATAKConstants.getVersionName();
            }
            // getFullVersionName() appends ".<versionCode>"; show "5.7.0.15 (b75ee790)" only
            return v == null ? "?" : v.replaceFirst("\\)\\.\\d+$", ")");
        } catch (Exception e) {
            return "?";
        }
    }
}
