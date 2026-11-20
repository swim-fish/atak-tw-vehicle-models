package com.atakmap.android.twvehicles.plugin;

import android.app.AlertDialog;
import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.style.ForegroundColorSpan;
import android.text.style.StyleSpan;

import java.util.List;
import java.util.Map;

/**
 * The summary shown before a pack is applied (plan 4.1): pack title, id and version, and
 * the models that will be overridden (listed first and highlighted, with their current
 * owner), added, updated, removed or stay shadowed by a pack installed later. Buttons
 * 安裝 and 取消; the dialog cannot be dismissed otherwise, so exactly one of the two
 * callbacks runs. When the dialog goes away without an answer (the plugin stopped, or the
 * Activity that hosts it, for example ATAK's settings screen, is closing), {@code onLost}
 * runs instead, so the caller can ask again elsewhere.
 *
 * <p>Must be called on the UI thread with an Activity context (the MapView's). Texts are
 * read from {@code plugin}, which the caller passes localised to the chosen UI language
 * ({@link PluginLocale#localized}).
 */
final class PackConfirmDialog {

    private static final int MAX_LISTED = 10;
    private static final int WARN_COLOR = Color.rgb(0xFF, 0x98, 0x00);

    private PackConfirmDialog() {
    }

    static AlertDialog show(Context ui, Context plugin, PackInstaller.Summary s,
            Runnable onInstall, Runnable onCancel, Runnable onLost) {
        SpannableStringBuilder sb = new SpannableStringBuilder();
        sb.append(plugin.getString(R.string.pack_header, s.title, s.packId, s.version));
        sb.append('\n');
        sb.append(s.installedVersion > 0
                ? plugin.getString(R.string.pack_installed_version, s.installedVersion,
                        s.version)
                : plugin.getString(R.string.pack_not_installed));
        sb.append('\n');

        if (!s.overridden.isEmpty()) {
            sb.append('\n');
            int start = sb.length();
            sb.append(plugin.getString(R.string.pack_overridden_header,
                    s.overridden.size()));
            sb.append('\n');
            int n = 0;
            for (Map.Entry<String, String> e : s.overridden.entrySet()) {
                if (n++ == MAX_LISTED) {
                    sb.append("  ").append(plugin.getString(R.string.pack_more,
                            s.overridden.size())).append('\n');
                    break;
                }
                sb.append("  • ").append(plugin.getString(R.string.pack_overridden_item,
                        e.getKey(), owner(plugin, e.getValue()))).append('\n');
            }
            sb.append(plugin.getString(R.string.pack_override_note, s.packId)).append('\n');
            sb.setSpan(new StyleSpan(Typeface.BOLD), start, sb.length(),
                    Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            sb.setSpan(new ForegroundColorSpan(WARN_COLOR), start, sb.length(),
                    Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        }
        list(sb, plugin.getString(R.string.pack_added_header, s.added.size()), s.added,
                plugin);
        list(sb, plugin.getString(R.string.pack_updated_header, s.updated.size()),
                s.updated, plugin);
        if (!s.removed.isEmpty()) {
            sb.append('\n').append(plugin.getString(R.string.pack_removed_header,
                    s.removed.size())).append('\n');
            int n = 0;
            for (Map.Entry<String, String> e : s.removed.entrySet()) {
                if (n++ == MAX_LISTED) {
                    sb.append("  ").append(plugin.getString(R.string.pack_more,
                            s.removed.size())).append('\n');
                    break;
                }
                sb.append("  • ").append(e.getValue() == null ? e.getKey()
                        : plugin.getString(R.string.pack_removed_item_restored, e.getKey(),
                                owner(plugin, e.getValue()))).append('\n');
            }
        }
        if (!s.shadowed.isEmpty()) {
            sb.append('\n').append(plugin.getString(R.string.pack_shadowed_header,
                    s.shadowed.size())).append('\n');
            int n = 0;
            for (Map.Entry<String, String> e : s.shadowed.entrySet()) {
                if (n++ == MAX_LISTED) {
                    sb.append("  ").append(plugin.getString(R.string.pack_more,
                            s.shadowed.size())).append('\n');
                    break;
                }
                sb.append("  • ").append(plugin.getString(R.string.pack_shadowed_item,
                        e.getKey(), owner(plugin, e.getValue()))).append('\n');
            }
        }
        if (s.unchanged > 0)
            sb.append('\n').append(plugin.getString(R.string.pack_unchanged, s.unchanged))
                    .append('\n');
        sb.append('\n').append(plugin.getString(R.string.pack_unsigned_note));

        final boolean[] answered = new boolean[1];
        AlertDialog d = new AlertDialog.Builder(ui)
                .setTitle(plugin.getString(R.string.pack_dialog_title))
                .setMessage(sb)
                .setCancelable(false)
                .setPositiveButton(plugin.getString(R.string.pack_install),
                        (dialog, which) -> {
                            if (!answered[0]) {
                                answered[0] = true;
                                onInstall.run();
                            }
                        })
                .setNegativeButton(plugin.getString(R.string.pack_cancel),
                        (dialog, which) -> {
                            if (!answered[0]) {
                                answered[0] = true;
                                onCancel.run();
                            }
                        })
                .create();
        d.setCanceledOnTouchOutside(false);
        d.setOnDismissListener(dialog -> {
            if (!answered[0]) {
                answered[0] = true;
                onLost.run();
            }
        });
        d.show();
        return d;
    }

    private static void list(SpannableStringBuilder sb, String header, List<String> keys,
            Context plugin) {
        if (keys.isEmpty())
            return;
        sb.append('\n').append(header).append('\n');
        int n = 0;
        for (String k : keys) {
            if (n++ == MAX_LISTED) {
                sb.append("  ").append(plugin.getString(R.string.pack_more, keys.size()))
                        .append('\n');
                break;
            }
            sb.append("  • ").append(k).append('\n');
        }
    }

    /**
     * "builtin@13" -> "Built-in builtin@13" (or 內建 in zh-TW); pack owners unchanged.
     * {@code plugin} is the localised plugin context ({@link PluginLocale#localized}).
     */
    static String owner(Context plugin, String owner) {
        return owner.startsWith(AssetModelSource.ID + "@")
                ? plugin.getString(R.string.pack_builtin, owner)
                : owner;
    }
}
