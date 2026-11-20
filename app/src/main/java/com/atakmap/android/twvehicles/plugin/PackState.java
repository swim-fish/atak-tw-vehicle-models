package com.atakmap.android.twvehicles.plugin;

import com.atakmap.coremap.filesystem.FileSystemUtils;
import com.atakmap.coremap.io.IOProviderFactory;
import com.atakmap.coremap.log.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.TimeZone;

/**
 * {@code packs/state.json}: the installed packs in install order, and the overrides that
 * the last registration applied.
 *
 * <pre>
 * {
 *   "schema": 1,
 *   "next_order": 3,
 *   "packs": [
 *     {"id": "test-a", "version": 2, "title": "...", "order": 1,
 *      "installed_at": "2026-11-19T08:00:00Z", "updated_at": "2026-11-19T09:00:00Z"}
 *   ],
 *   "overrides": [
 *     {"category": "...", "name": "...",
 *      "previous": {"id": "builtin", "version": "13"},
 *      "by": {"id": "test-b", "version": "1"}}
 *   ],
 *   "registered": [
 *     {"category": "...", "name": "...", "source": "builtin", "file": "tw-taxi.zip",
 *      "sha256": "..."}
 *   ]
 * }
 * </pre>
 *
 * <p>{@code order} is assigned once, when a pack id is first installed, and kept when the
 * pack is upgraded; packs register in ascending order after {@code builtin}, and a later
 * one wins a category/name conflict. {@code overrides} is rewritten after every
 * registration; a version is the pack version, or the catalog version for
 * {@code builtin}.
 *
 * <p>{@code registered} lists every model in effect after the last registration (the
 * winner of each category/name) with its archive. The next registration compares it with
 * the new one to find the palette icons that became stale: models whose source is gone
 * or no longer provides them, and models whose effective archive changed. It is absent
 * until the first registration by a plugin that writes it.
 */
final class PackState {

    private static final String TAG = TwVehicleModelsPlugin.TAG;
    static final int SCHEMA = 1;

    static final class Pack {
        String id;
        int version;
        String title;
        int order;
        String installedAt;
        String updatedAt;
    }

    /** One model of {@code previous} replaced by the same category/name of {@code by}. */
    static final class OverrideRecord {
        final String category, name, previousId, previousVersion, byId, byVersion;

        OverrideRecord(String category, String name, String previousId, String previousVersion,
                String byId, String byVersion) {
            this.category = category;
            this.name = name;
            this.previousId = previousId;
            this.previousVersion = previousVersion;
            this.byId = byId;
            this.byVersion = byVersion;
        }

        String key() {
            return category + "/" + name;
        }

        @Override
        public String toString() {
            return "Override " + key() + ": " + previousId + "@" + previousVersion + " -> "
                    + byId + "@" + byVersion;
        }

        @Override
        public boolean equals(Object o) {
            if (!(o instanceof OverrideRecord))
                return false;
            OverrideRecord x = (OverrideRecord) o;
            return category.equals(x.category) && name.equals(x.name)
                    && previousId.equals(x.previousId)
                    && previousVersion.equals(x.previousVersion)
                    && byId.equals(x.byId) && byVersion.equals(x.byVersion);
        }

        @Override
        public int hashCode() {
            return Objects.hash(category, name, previousId, previousVersion, byId,
                    byVersion);
        }
    }

    /** The effective model of one category/name and its archive. */
    static final class RegRecord {
        final String category, name, sourceId, file, sha;

        RegRecord(String category, String name, String sourceId, String file, String sha) {
            this.category = category;
            this.name = name;
            this.sourceId = sourceId;
            this.file = file;
            this.sha = sha;
        }

        @Override
        public boolean equals(Object o) {
            if (!(o instanceof RegRecord))
                return false;
            RegRecord x = (RegRecord) o;
            return category.equals(x.category) && name.equals(x.name)
                    && sourceId.equals(x.sourceId) && file.equals(x.file)
                    && sha.equals(x.sha);
        }

        @Override
        public int hashCode() {
            return Objects.hash(category, name, sourceId, file, sha);
        }
    }

    final List<Pack> packs = new ArrayList<>();
    final List<OverrideRecord> overrides = new ArrayList<>();
    /** Models in effect after the last registration; null when never recorded. */
    List<RegRecord> registered;
    int nextOrder = 1;

    Pack find(String id) {
        for (Pack p : packs) {
            if (p.id.equals(id))
                return p;
        }
        return null;
    }

    /** The packs sorted by install order. */
    List<Pack> inOrder() {
        List<Pack> list = new ArrayList<>(packs);
        Collections.sort(list, new Comparator<Pack>() {
            @Override
            public int compare(Pack a, Pack b) {
                return Integer.compare(a.order, b.order);
            }
        });
        return list;
    }

    static PackState load(File file) {
        PackState s = new PackState();
        if (!IOProviderFactory.exists(file))
            return s;
        try (InputStream is = IOProviderFactory.getInputStream(file)) {
            JSONObject o = new JSONObject(new String(FileSystemUtils.read(is),
                    StandardCharsets.UTF_8));
            JSONArray packs = o.optJSONArray("packs");
            for (int i = 0; packs != null && i < packs.length(); i++) {
                JSONObject p = packs.getJSONObject(i);
                Pack pack = new Pack();
                pack.id = p.getString("id");
                pack.version = p.getInt("version");
                pack.title = p.optString("title", pack.id);
                pack.order = p.getInt("order");
                pack.installedAt = p.optString("installed_at", "");
                pack.updatedAt = p.optString("updated_at", pack.installedAt);
                if (s.find(pack.id) == null)
                    s.packs.add(pack);
                s.nextOrder = Math.max(s.nextOrder, pack.order + 1);
            }
            s.nextOrder = Math.max(s.nextOrder, o.optInt("next_order", 1));
            JSONArray ov = o.optJSONArray("overrides");
            for (int i = 0; ov != null && i < ov.length(); i++) {
                JSONObject x = ov.getJSONObject(i);
                JSONObject prev = x.getJSONObject("previous");
                JSONObject by = x.getJSONObject("by");
                s.overrides.add(new OverrideRecord(x.getString("category"), x.getString("name"),
                        prev.getString("id"), prev.getString("version"),
                        by.getString("id"), by.getString("version")));
            }
            JSONArray reg = o.optJSONArray("registered");
            if (reg != null) {
                s.registered = new ArrayList<>();
                for (int i = 0; i < reg.length(); i++) {
                    JSONObject x = reg.getJSONObject(i);
                    s.registered.add(new RegRecord(x.getString("category"),
                            x.getString("name"), x.getString("source"),
                            x.getString("file"), x.optString("sha256", "")));
                }
            }
        } catch (Exception e) {
            Log.e(TAG, "Cannot read " + file + "; treating it as empty", e);
        }
        return s;
    }

    /** Write to a temporary file and rename it over {@code file}. */
    void save(File file) throws Exception {
        JSONObject o = new JSONObject();
        o.put("schema", SCHEMA);
        o.put("next_order", nextOrder);
        JSONArray packs = new JSONArray();
        for (Pack p : inOrder()) {
            JSONObject x = new JSONObject();
            x.put("id", p.id);
            x.put("version", p.version);
            x.put("title", p.title);
            x.put("order", p.order);
            x.put("installed_at", p.installedAt);
            x.put("updated_at", p.updatedAt);
            packs.put(x);
        }
        o.put("packs", packs);
        JSONArray ov = new JSONArray();
        for (OverrideRecord x : overrides) {
            JSONObject j = new JSONObject();
            j.put("category", x.category);
            j.put("name", x.name);
            j.put("previous", new JSONObject().put("id", x.previousId)
                    .put("version", x.previousVersion));
            j.put("by", new JSONObject().put("id", x.byId).put("version", x.byVersion));
            ov.put(j);
        }
        o.put("overrides", ov);
        if (registered != null) {
            JSONArray reg = new JSONArray();
            for (RegRecord x : registered) {
                reg.put(new JSONObject().put("category", x.category).put("name", x.name)
                        .put("source", x.sourceId).put("file", x.file)
                        .put("sha256", x.sha));
            }
            o.put("registered", reg);
        }

        File dir = file.getParentFile();
        if (dir != null && !IOProviderFactory.exists(dir) && !IOProviderFactory.mkdirs(dir))
            throw new Exception("cannot create " + dir);
        File tmp = new File(dir, file.getName() + ".tmp");
        try (OutputStream os = IOProviderFactory.getOutputStream(tmp)) {
            os.write((o.toString(2) + "\n").getBytes(StandardCharsets.UTF_8));
        }
        // rename(2) replaces the target atomically; fall back to delete + rename
        if (!IOProviderFactory.renameTo(tmp, file)) {
            IOProviderFactory.delete(file);
            if (!IOProviderFactory.renameTo(tmp, file))
                throw new Exception("cannot rename " + tmp + " to " + file);
        }
    }

    static String now() {
        SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.ROOT);
        f.setTimeZone(TimeZone.getTimeZone("UTC"));
        return f.format(new Date());
    }
}
