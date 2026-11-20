package com.atakmap.android.twvehicles.plugin;

import com.atakmap.coremap.io.IOProviderFactory;

import org.json.JSONArray;
import org.json.JSONObject;
import org.json.JSONTokener;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.nio.ByteBuffer;
import java.nio.CharBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.CRC32;
import java.util.zip.DataFormatException;
import java.util.zip.Inflater;

/**
 * Checks a model pack ({@code .twvm}) against the pack rules.
 *
 * <p>This is the Java port of {@code tools/verify_pack.py}, which is the reference. The two
 * must apply the same rules with the same limits (README, "Model packs"); change both
 * together. Like the Python version, {@link #verify} returns a list of problems and an
 * empty list means the pack is accepted. Any problem rejects the whole pack.
 *
 * <p>The ZIP central directory is parsed here rather than with {@code java.util.zip}, so
 * that the original entry names, the general purpose flags (encryption), the compression
 * method and the external attributes (symbolic links) can be checked as stored. Entry data
 * is read with a byte limit, never trusting the declared sizes, and its CRC-32 checked.
 *
 * <p>The checks only establish that the pack is well formed and was not damaged or
 * truncated: whoever builds a pack can change the content and the hashes together. Packs
 * are not signed.
 */
final class PackVerifier {

    private PackVerifier() {
    }

    static final int SCHEMA = 1;

    // ---- limits (same values as tools/verify_pack.py) -----------------------------------
    static final long MAX_PACK_BYTES = 50L * 1024 * 1024;           // the .twvm file
    static final int MAX_MODEL_ZIP_BYTES = 700 * 1024;              // one model archive
    static final int MAX_ENTRIES = 500;                             // entries in the pack ZIP
    static final long MAX_UNCOMPRESSED_BYTES = 200L * 1024 * 1024;  // all pack entries
    static final int MAX_JSON_BYTES = 1024 * 1024;                  // pack.json, catalog.json
    static final int MAX_MODEL_UNCOMPRESSED_BYTES = 16 * 1024 * 1024; // .DAE + .png of a model
    static final int MAX_NAME_CHARS = 80;                           // category, model, alias
    static final int MAX_TITLE_CHARS = 100;

    // ---- name rules (same patterns as tools/verify_pack.py) -----------------------------
    static final Pattern PACK_ID_RE = Pattern.compile("[a-z0-9][a-z0-9._-]{0,63}");
    /** Pack ids that are not allowed: the APK source and names used in {@code packs/}. */
    static final Set<String> RESERVED_PACK_IDS = Collections.unmodifiableSet(
            new HashSet<>(Arrays.asList("builtin", ".staging", "state.json")));
    static final Pattern DIRECTORY_RE = Pattern.compile("[a-z0-9][a-z0-9_-]{0,31}");
    static final Pattern ARCHIVE_RE = Pattern.compile("[A-Za-z0-9][A-Za-z0-9._-]{0,63}\\.zip");
    static final Pattern MEMBER_RE = Pattern.compile("[A-Za-z0-9][A-Za-z0-9._-]{0,63}");
    static final Pattern VERSION_RE = Pattern.compile(
            "(0|[1-9][0-9]{0,3})\\.(0|[1-9][0-9]{0,3})\\.(0|[1-9][0-9]{0,3})");
    static final Pattern SHA256_RE = Pattern.compile("[0-9a-f]{64}");
    private static final Pattern DRIVE_RE = Pattern.compile("^[A-Za-z]:.*", Pattern.DOTALL);
    /** Characters a category or model name must not contain (plus control characters). */
    static final String FORBIDDEN_NAME_CHARS = "/\\:*?\"<>|";

    static final String PACK_JSON = "pack.json";
    static final String CATALOG_JSON = "catalog.json";

    private static final int METHOD_STORED = 0;
    private static final int METHOD_DEFLATED = 8;

    /** Outcome of {@link #verify}. The JSON fields are set only when they could be read. */
    static final class Result {
        final List<String> problems = new ArrayList<>();
        JSONObject pack;
        JSONObject catalog;
        byte[] packBytes;
        byte[] catalogBytes;
        /** Entry path -> SHA-256 of every model archive the catalog lists. */
        final Map<String, String> archives = new LinkedHashMap<>();

        boolean ok() {
            return problems.isEmpty();
        }
    }

    // =====================================================================================
    // Entry points
    // =====================================================================================

    /**
     * All pack rules. {@code pluginVersion} (X.Y.Z) also rejects packs whose
     * {@code min_plugin} is newer; null skips that check.
     */
    static Result verify(File file, String pluginVersion) {
        Result r = new Result();
        long size = IOProviderFactory.length(file);
        if (size > MAX_PACK_BYTES) {
            r.problems.add("pack: " + size + " bytes, over " + MAX_PACK_BYTES);
            return r;
        }
        try (RandomAccessFile raf = IOProviderFactory.getRandomAccessFile(file, "r")) {
            verify(new FileData(raf), pluginVersion, r);
        } catch (IOException e) {
            r.problems.add("pack: unreadable (" + e.getMessage() + ")");
        }
        return r;
    }

    /**
     * Write {@code pack.json}, {@code catalog.json} and the model archives of a pack that
     * {@link #verify} accepted to {@code dir}, checking every archive's SHA-256 again.
     */
    static void extract(File file, Result verified, File dir) throws IOException {
        try (RandomAccessFile raf = IOProviderFactory.getRandomAccessFile(file, "r")) {
            Zip zip = Zip.open(new FileData(raf));
            Map<String, Zip.Entry> byName = new LinkedHashMap<>();
            for (Zip.Entry e : zip.entries)
                byName.put(e.name, e);
            write(new File(dir, PACK_JSON), verified.packBytes);
            write(new File(dir, CATALOG_JSON), verified.catalogBytes);
            for (Map.Entry<String, String> a : verified.archives.entrySet()) {
                Zip.Entry e = byName.get(a.getKey());
                if (e == null)
                    throw new IOException(a.getKey() + ": missing");
                byte[] body = zip.read(e, MAX_MODEL_ZIP_BYTES);
                if (!sha256(body).equals(a.getValue()))
                    throw new IOException("hash chain: SHA-256 of " + a.getKey()
                            + " differs from catalog.json");
                File out = new File(dir, a.getKey());
                File parent = out.getParentFile();
                if (parent != null && !IOProviderFactory.exists(parent)
                        && !IOProviderFactory.mkdirs(parent))
                    throw new IOException("cannot create " + parent);
                write(out, body);
            }
        }
    }

    private static void write(File f, byte[] data) throws IOException {
        try (OutputStream os = IOProviderFactory.getOutputStream(f)) {
            os.write(data);
        }
    }

    // =====================================================================================
    // Rules (mirror tools/verify_pack.py; keep the order of the checks)
    // =====================================================================================

    private static void verify(Data data, String pluginVersion, Result r) throws IOException {
        List<String> problems = r.problems;
        Zip zip;
        try {
            zip = Zip.open(data);
        } catch (ZipFormatException e) {
            problems.add("pack: not a ZIP file (" + e.getMessage() + ")");
            return;
        }
        List<Zip.Entry> infos = zip.entries;
        if (infos.size() > MAX_ENTRIES) {
            problems.add("pack: " + infos.size() + " entries, over " + MAX_ENTRIES);
            return;
        }
        for (Zip.Entry e : infos) {
            String p = pathProblem(e);
            if (p != null)
                problems.add(p);
        }
        if (!problems.isEmpty())
            return;
        Set<String> lower = new HashSet<>();
        long declared = 0;
        Map<String, Zip.Entry> byName = new LinkedHashMap<>();
        for (Zip.Entry e : infos) {
            if (!lower.add(e.name.toLowerCase(Locale.ROOT))) {
                problems.add("pack: duplicate entry names (ignoring case)");
                return;
            }
            declared += e.size;
            byName.put(e.name, e);
        }
        if (declared > MAX_UNCOMPRESSED_BYTES) {
            problems.add("pack: " + declared + " bytes uncompressed, over "
                    + MAX_UNCOMPRESSED_BYTES);
            return;
        }
        for (String required : new String[] {
                PACK_JSON, CATALOG_JSON
        }) {
            if (!byName.containsKey(required)) {
                problems.add("pack: " + required + " missing");
                return;
            }
        }
        Object pack, catalog;
        try {
            r.packBytes = zip.read(byName.get(PACK_JSON), MAX_JSON_BYTES);
            r.catalogBytes = zip.read(byName.get(CATALOG_JSON), MAX_JSON_BYTES);
            pack = parseJson(r.packBytes);
            catalog = parseJson(r.catalogBytes);
        } catch (Exception e) {
            problems.add("pack: unreadable pack.json or catalog.json (" + e.getMessage() + ")");
            return;
        }
        checkPackJson(pack, r.catalogBytes, pluginVersion, problems);
        Map<String, String> expected = new LinkedHashMap<>();
        checkCatalog(catalog, problems, expected);
        if (!problems.isEmpty())
            return;
        r.pack = (JSONObject) pack;
        r.catalog = (JSONObject) catalog;

        // Structure: pack.json, catalog.json, the listed archives and, optionally,
        // directory entries of the catalog's directories.  Nothing else.
        Set<String> directories = new HashSet<>();
        for (String p : expected.keySet())
            directories.add(p.substring(0, p.indexOf('/')) + "/");
        long total = r.packBytes.length + r.catalogBytes.length;
        for (Zip.Entry info : infos) {
            String n = info.name;
            if (n.equals(PACK_JSON) || n.equals(CATALOG_JSON))
                continue;
            if (n.endsWith("/")) {
                if (!directories.contains(n))
                    problems.add("pack: unexpected directory " + quote(n));
                continue;
            }
            if (!expected.containsKey(n)) {
                problems.add("pack: unexpected entry " + quote(n));
                continue;
            }
            byte[] body;
            try {
                body = zip.read(info, MAX_MODEL_ZIP_BYTES);
            } catch (LimitException e) {
                problems.add(n + ": over " + MAX_MODEL_ZIP_BYTES + " bytes");
                continue;
            } catch (IOException e) {
                problems.add(n + ": unreadable (" + e.getMessage() + ")");
                continue;
            }
            total += body.length;
            if (!sha256(body).equals(expected.get(n))) {
                problems.add("hash chain: SHA-256 of " + n + " differs from catalog.json");
                continue;
            }
            checkModelZip(n, body, problems);
        }
        if (total > MAX_UNCOMPRESSED_BYTES)
            problems.add("pack: " + total + " bytes uncompressed, over "
                    + MAX_UNCOMPRESSED_BYTES);
        for (String m : new TreeSet<>(expected.keySet())) {
            if (!byName.containsKey(m))
                problems.add("pack: " + m + " listed in catalog.json but missing");
        }
        r.archives.putAll(expected);
    }

    /** Unsafe ZIP entry: '..', absolute path, backslash, symbolic link, encryption. */
    static String pathProblem(Zip.Entry info) {
        String n = info.name;
        if (n.isEmpty())
            return "empty entry name";
        if (n.indexOf('\\') >= 0 || n.indexOf('\0') >= 0)
            return quote(n) + ": backslash or NUL in entry name";
        if (n.startsWith("/") || DRIVE_RE.matcher(n).matches())
            return quote(n) + ": absolute path";
        String trimmed = n;
        while (trimmed.endsWith("/"))
            trimmed = trimmed.substring(0, trimmed.length() - 1);
        for (String part : trimmed.split("/", -1)) {
            if (part.isEmpty() || part.equals(".") || part.equals(".."))
                return quote(n) + ": empty, '.' or '..' path segment";
        }
        for (int i = 0; i < n.length(); i++) {
            char c = n.charAt(i);
            if (c < 0x20 || c == 0x7f)
                return quote(n) + ": control character in entry name";
        }
        if (((info.externalAttr >>> 16) & 0xF000) == 0xA000)
            return quote(n) + ": symbolic link";
        if ((info.flags & 0x1) != 0)
            return quote(n) + ": encrypted";
        if (info.method != METHOD_STORED && info.method != METHOD_DEFLATED)
            return quote(n) + ": compression method " + info.method;
        return null;
    }

    /** One model archive: exactly one upper-case .DAE and one PNG, both at the root. */
    static void checkModelZip(String path, byte[] data, List<String> problems) {
        if (data.length > MAX_MODEL_ZIP_BYTES)
            problems.add(path + ": " + data.length + " bytes, over " + MAX_MODEL_ZIP_BYTES);
        Zip zip;
        try {
            zip = Zip.open(new BytesData(data));
        } catch (IOException e) {
            problems.add(path + ": not a ZIP file (" + e.getMessage() + ")");
            return;
        }
        List<String> names = new ArrayList<>();
        for (Zip.Entry e : zip.entries)
            names.add(e.name);
        if (zip.entries.size() != 2) {
            problems.add(path + ": " + zip.entries.size() + " entries " + pyList(names)
                    + ", expected a .DAE and a .png");
            return;
        }
        long total = 0;
        for (Zip.Entry info : zip.entries) {
            String p = pathProblem(info);
            if (p != null) {
                problems.add(path + ": " + p);
                continue;
            }
            if (!MEMBER_RE.matcher(info.name).matches()) {
                problems.add(path + ": entry " + quote(info.name)
                        + " not a plain root file name");
                continue;
            }
            try {
                total += zip.read(info, MAX_MODEL_UNCOMPRESSED_BYTES).length;
            } catch (IOException e) {
                problems.add(path + ": " + e.getMessage());
            }
        }
        if (total > MAX_MODEL_UNCOMPRESSED_BYTES)
            problems.add(path + ": " + total + " bytes uncompressed, over "
                    + MAX_MODEL_UNCOMPRESSED_BYTES);
        int dae = 0, png = 0;
        for (String n : names) {
            if (n.endsWith(".DAE"))
                dae++;
            if (n.toLowerCase(Locale.ROOT).endsWith(".png"))
                png++;
        }
        if (dae != 1 || png != 1)
            problems.add(path + ": entries " + pyList(names)
                    + ", expected one upper-case .DAE and one .png");
    }

    static void checkPackJson(Object packObj, byte[] catalogBytes, String pluginVersion,
            List<String> problems) {
        if (!(packObj instanceof JSONObject)) {
            problems.add("pack.json: not a JSON object");
            return;
        }
        JSONObject pack = (JSONObject) packObj;
        Object schema = pack.opt("schema");
        if (!(schema instanceof Number) || ((Number) schema).doubleValue() != SCHEMA)
            problems.add("pack.json: schema " + repr(schema) + ", expected " + SCHEMA);
        Object pid = pack.opt("id");
        if (!(pid instanceof String) || !PACK_ID_RE.matcher((String) pid).matches())
            problems.add("pack.json: id " + repr(pid) + " does not match "
                    + PACK_ID_RE.pattern());
        else if (RESERVED_PACK_IDS.contains(pid))
            problems.add("pack.json: id " + repr(pid) + " is reserved");
        Object ver = pack.opt("version");
        if (!isInteger(ver) || ((Number) ver).longValue() < 1
                || ((Number) ver).longValue() > Integer.MAX_VALUE)
            problems.add("pack.json: version " + repr(ver) + " is not a positive integer");
        Object minPluginObj = pack.opt("min_plugin");
        int[] minPlugin = parseVersion(minPluginObj);
        if (minPlugin == null) {
            problems.add("pack.json: min_plugin " + repr(minPluginObj) + " is not X.Y.Z");
        } else if (pluginVersion != null) {
            int[] current = parseVersion(pluginVersion);
            if (current == null)
                throw new IllegalArgumentException("plugin version " + pluginVersion
                        + " is not X.Y.Z");
            if (compareVersions(minPlugin, current) > 0)
                problems.add("pack.json: needs plugin " + minPluginObj + ", this is "
                        + pluginVersion);
        }
        Object title = pack.opt("title");
        if (!(title instanceof String) || strip((String) title).isEmpty()
                || codePoints((String) title) > MAX_TITLE_CHARS) {
            problems.add("pack.json: title missing or longer than " + MAX_TITLE_CHARS);
        } else {
            String t = (String) title;
            for (int i = 0; i < t.length(); i++) {
                if (t.charAt(i) < 0x20) {
                    problems.add("pack.json: control character in title");
                    break;
                }
            }
        }
        Object sha = pack.opt("catalog_sha256");
        if (!(sha instanceof String) || !SHA256_RE.matcher((String) sha).matches())
            problems.add("pack.json: catalog_sha256 is not 64 lower-case hex digits");
        else if (!sha256(catalogBytes).equals(sha))
            problems.add("hash chain: SHA-256 of catalog.json differs from "
                    + "pack.json catalog_sha256");
    }

    /** Catalog structure and names; fills {@code expected} with entry path -> sha256. */
    static void checkCatalog(Object catalogObj, List<String> problems,
            Map<String, String> expected) {
        if (!(catalogObj instanceof JSONObject)) {
            problems.add("catalog.json: not a JSON object");
            return;
        }
        JSONObject catalog = (JSONObject) catalogObj;
        Object v = catalog.opt("version");
        if (!isInteger(v) || ((Number) v).longValue() < 0)
            problems.add("catalog.json: version " + repr(v) + " is not an integer");
        Object catsObj = catalog.opt("categories");
        if (!(catsObj instanceof JSONArray) || ((JSONArray) catsObj).length() == 0) {
            problems.add("catalog.json: no categories");
            return;
        }
        JSONArray cats = (JSONArray) catsObj;
        Set<String> directories = new HashSet<>();
        Set<List<Object>> keys = new HashSet<>();
        List<String> aliasWhere = new ArrayList<>();
        List<List<Object>> aliasKeys = new ArrayList<>();
        for (int ci = 0; ci < cats.length(); ci++) {
            String where = "catalog.json: category " + ci;
            Object catObj = cats.opt(ci);
            if (!(catObj instanceof JSONObject)) {
                problems.add(where + ": not an object");
                continue;
            }
            JSONObject cat = (JSONObject) catObj;
            String p = nameProblem(cat.opt("name"), where + " name");
            if (p != null)
                problems.add(p);
            Object cname = cat.opt("name");
            Object dObj = cat.opt("directory");
            String d = null;
            if (!(dObj instanceof String) || !DIRECTORY_RE.matcher((String) dObj).matches()) {
                problems.add(where + ": directory " + repr(dObj) + " does not match "
                        + DIRECTORY_RE.pattern());
            } else {
                d = (String) dObj;
                if (!directories.add(d))
                    problems.add(where + ": directory " + repr(d) + " used by two categories");
            }
            Object vehiclesObj = cat.opt("vehicles");
            if (!(vehiclesObj instanceof JSONArray) || ((JSONArray) vehiclesObj).length() == 0) {
                problems.add(where + ": no vehicles");
                continue;
            }
            JSONArray vehicles = (JSONArray) vehiclesObj;
            for (int vi = 0; vi < vehicles.length(); vi++) {
                String vwhere = where + " vehicle " + vi;
                Object vehObj = vehicles.opt(vi);
                if (!(vehObj instanceof JSONObject)) {
                    problems.add(vwhere + ": not an object");
                    continue;
                }
                JSONObject veh = (JSONObject) vehObj;
                p = nameProblem(veh.opt("name"), vwhere + " name");
                List<Object> key = Arrays.asList(cname, veh.opt("name"));
                if (p != null)
                    problems.add(p);
                else if (keys.contains(key))
                    problems.add(vwhere + ": duplicate " + cname + "/" + veh.opt("name"));
                keys.add(key);
                Object fObj = veh.opt("file");
                String f = null;
                if (!(fObj instanceof String) || !ARCHIVE_RE.matcher((String) fObj).matches())
                    problems.add(vwhere + ": file " + repr(fObj) + " does not match "
                            + ARCHIVE_RE.pattern());
                else
                    f = (String) fObj;
                Object shaObj = veh.opt("sha256");
                String sha = null;
                if (!(shaObj instanceof String) || !SHA256_RE.matcher((String) shaObj).matches())
                    problems.add(vwhere + ": sha256 is not 64 lower-case hex digits");
                else
                    sha = (String) shaObj;
                if (d != null && f != null) {
                    String path = d + "/" + f;
                    if (expected.containsKey(path))
                        problems.add(vwhere + ": " + path + " listed twice");
                    else if (sha != null)
                        expected.put(path, sha);
                }
                Object off = veh.opt("offset");
                if (off != null && off != JSONObject.NULL) {
                    boolean good = off instanceof JSONArray && ((JSONArray) off).length() == 3;
                    for (int k = 0; good && k < 3; k++) {
                        Object x = ((JSONArray) off).opt(k);
                        good = x instanceof Number;
                    }
                    if (!good)
                        problems.add(vwhere + ": offset is not three numbers");
                }
                Object al = veh.has("aliases") ? veh.opt("aliases") : new JSONArray();
                if (!(al instanceof JSONArray)) {
                    problems.add(vwhere + ": aliases is not a list");
                    continue;
                }
                JSONArray aliases = (JSONArray) al;
                for (int ai = 0; ai < aliases.length(); ai++) {
                    String awhere = vwhere + " alias " + ai;
                    Object aObj = aliases.opt(ai);
                    if (!(aObj instanceof JSONObject)) {
                        problems.add(awhere + ": not an object");
                        continue;
                    }
                    JSONObject a = (JSONObject) aObj;
                    for (String field : new String[] {
                            "category", "name"
                    }) {
                        String q = nameProblem(a.opt(field), awhere + " " + field);
                        if (q != null)
                            problems.add(q);
                    }
                    aliasWhere.add(awhere);
                    aliasKeys.add(Arrays.asList(a.opt("category"), a.opt("name")));
                }
            }
        }
        Set<List<Object>> seen = new HashSet<>();
        for (int i = 0; i < aliasKeys.size(); i++) {
            List<Object> key = aliasKeys.get(i);
            if (keys.contains(key) || seen.contains(key))
                problems.add(aliasWhere.get(i) + ": " + key.get(0) + "/" + key.get(1)
                        + " collides with another name");
            seen.add(key);
        }
        Object retiredObj = catalog.has("retired_categories")
                ? catalog.opt("retired_categories")
                : new JSONArray();
        if (!(retiredObj instanceof JSONArray)) {
            problems.add("catalog.json: retired_categories is not a list");
        } else {
            JSONArray retired = (JSONArray) retiredObj;
            for (int ri = 0; ri < retired.length(); ri++) {
                String q = nameProblem(retired.opt(ri),
                        "catalog.json: retired_categories " + ri);
                if (q != null)
                    problems.add(q);
            }
        }
    }

    static String nameProblem(Object value, String what) {
        if (!(value instanceof String) || ((String) value).isEmpty())
            return what + ": missing or not a string";
        String s = (String) value;
        if (codePoints(s) > MAX_NAME_CHARS)
            return what + " " + repr(s) + ": longer than " + MAX_NAME_CHARS + " characters";
        if (!s.equals(strip(s)))
            return what + " " + repr(s) + ": leading or trailing white space";
        if (s.equals(".") || s.equals(".."))
            return what + " " + repr(s) + ": not a name";
        TreeSet<Character> bad = new TreeSet<>();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (FORBIDDEN_NAME_CHARS.indexOf(c) >= 0 || c < 0x20 || c == 0x7f)
                bad.add(c);
        }
        if (!bad.isEmpty()) {
            StringBuilder sb = new StringBuilder();
            for (char c : bad)
                sb.append(c);
            return what + " " + repr(s) + ": contains " + repr(sb.toString());
        }
        return null;
    }

    // =====================================================================================
    // Helpers
    // =====================================================================================

    /** X.Y.Z as three integers, or null. */
    static int[] parseVersion(Object text) {
        if (!(text instanceof String))
            return null;
        Matcher m = VERSION_RE.matcher((String) text);
        if (!m.matches())
            return null;
        return new int[] {
                Integer.parseInt(m.group(1)), Integer.parseInt(m.group(2)),
                Integer.parseInt(m.group(3))
        };
    }

    static int compareVersions(int[] a, int[] b) {
        for (int i = 0; i < 3; i++) {
            if (a[i] != b[i])
                return Integer.compare(a[i], b[i]);
        }
        return 0;
    }

    /** The leading X.Y.Z of a version name such as {@code 0.2.0 (abc) - [5.6.0]}. */
    static String pluginVersion(String versionName) {
        Matcher m = Pattern.compile("^\\s*(\\d+\\.\\d+\\.\\d+)").matcher(
                versionName == null ? "" : versionName);
        return m.find() ? m.group(1) : null;
    }

    private static boolean isInteger(Object o) {
        return o instanceof Integer || o instanceof Long
                || o instanceof java.math.BigInteger;
    }

    /** Python str.strip(): removes leading and trailing white space. */
    private static String strip(String s) {
        int b = 0, e = s.length();
        while (b < e && isSpace(s.charAt(b)))
            b++;
        while (e > b && isSpace(s.charAt(e - 1)))
            e--;
        return s.substring(b, e);
    }

    private static boolean isSpace(char c) {
        return Character.isWhitespace(c) || Character.isSpaceChar(c)
                || (c >= 0x1c && c <= 0x1f);
    }

    private static int codePoints(String s) {
        return s.codePointCount(0, s.length());
    }

    /** A list of names formatted like Python's repr(), for identical messages. */
    private static String pyList(List<String> names) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < names.size(); i++)
            sb.append(i == 0 ? "" : ", ").append(quote(names.get(i)));
        return sb.append(']').toString();
    }

    private static String quote(String s) {
        return "'" + s + "'";
    }

    private static String repr(Object o) {
        if (o == null || o == JSONObject.NULL)
            return "None";
        if (o instanceof String)
            return quote((String) o);
        return String.valueOf(o);
    }

    /** Strict JSON: UTF-8 without BOM, one value, nothing after it. */
    private static Object parseJson(byte[] bytes) throws Exception {
        String text;
        try {
            CharBuffer cb = StandardCharsets.UTF_8.newDecoder()
                    .onMalformedInput(CodingErrorAction.REPORT)
                    .onUnmappableCharacter(CodingErrorAction.REPORT)
                    .decode(ByteBuffer.wrap(bytes));
            text = cb.toString();
        } catch (CharacterCodingException e) {
            throw new Exception("not UTF-8");
        }
        if (text.startsWith("\uFEFF"))
            throw new Exception("UTF-8 byte order mark");
        JSONTokener t = new JSONTokener(text);
        Object value = t.nextValue();
        if (t.nextClean() != 0)
            throw new Exception("extra data after the JSON value");
        return value;
    }

    static String sha256(byte[] data) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            return hex(md.digest(data));
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    private static String hex(byte[] digest) {
        StringBuilder sb = new StringBuilder();
        for (byte b : digest)
            sb.append(String.format("%02x", b));
        return sb.toString();
    }

    // =====================================================================================
    // Minimal ZIP reader: central directory, local headers, stored and deflated data
    // =====================================================================================

    /** Random access to the bytes of a ZIP file. */
    interface Data {
        long length() throws IOException;

        void read(long pos, byte[] buf, int off, int len) throws IOException;
    }

    private static final class FileData implements Data {
        private final RandomAccessFile raf;

        FileData(RandomAccessFile raf) {
            this.raf = raf;
        }

        @Override
        public long length() throws IOException {
            return raf.length();
        }

        @Override
        public void read(long pos, byte[] buf, int off, int len) throws IOException {
            raf.seek(pos);
            raf.readFully(buf, off, len);
        }
    }

    private static final class BytesData implements Data {
        private final byte[] data;

        BytesData(byte[] data) {
            this.data = data;
        }

        @Override
        public long length() {
            return data.length;
        }

        @Override
        public void read(long pos, byte[] buf, int off, int len) throws IOException {
            if (pos < 0 || pos + len > data.length)
                throw new ZipFormatException("truncated");
            System.arraycopy(data, (int) pos, buf, off, len);
        }
    }

    static class ZipFormatException extends IOException {
        ZipFormatException(String msg) {
            super(msg);
        }
    }

    /** Entry data larger than the caller's limit. */
    static final class LimitException extends IOException {
        LimitException(String msg) {
            super(msg);
        }
    }

    static final class Zip {
        static final class Entry {
            String name;
            int flags, method;
            long crc, compressedSize, size, localOffset, externalAttr;
            byte[] rawName;
        }

        final Data data;
        final List<Entry> entries = new ArrayList<>();

        private Zip(Data data) {
            this.data = data;
        }

        static Zip open(Data data) throws IOException {
            Zip zip = new Zip(data);
            long len = data.length();
            if (len < 22)
                throw new ZipFormatException("File is not a zip file");
            // End of central directory record: the last one within 22 + 65535 bytes
            int tail = (int) Math.min(len, 22 + 65535);
            byte[] buf = new byte[tail];
            data.read(len - tail, buf, 0, tail);
            int eocd = -1;
            for (int i = tail - 22; i >= 0; i--) {
                if (u32(buf, i) == 0x06054b50L) {
                    eocd = i;
                    break;
                }
            }
            if (eocd < 0)
                throw new ZipFormatException("File is not a zip file");
            int disk = u16(buf, eocd + 4), cdDisk = u16(buf, eocd + 6);
            int countDisk = u16(buf, eocd + 8), count = u16(buf, eocd + 10);
            long cdSize = u32(buf, eocd + 12), cdOffset = u32(buf, eocd + 16);
            if (count == 0xFFFF || cdSize == 0xFFFFFFFFL || cdOffset == 0xFFFFFFFFL)
                throw new ZipFormatException("ZIP64 is not supported");
            if (disk != 0 || cdDisk != 0 || countDisk != count)
                throw new ZipFormatException("multi-disk ZIP files are not supported");
            long eocdPos = len - tail + eocd;
            if (cdOffset + cdSize > eocdPos)
                throw new ZipFormatException("bad central directory");
            if (cdSize > Integer.MAX_VALUE)
                throw new ZipFormatException("central directory too large");
            byte[] cd = new byte[(int) cdSize];
            data.read(cdOffset, cd, 0, cd.length);
            int p = 0;
            for (int i = 0; i < count; i++) {
                if (p + 46 > cd.length || u32(cd, p) != 0x02014b50L)
                    throw new ZipFormatException("bad central directory entry");
                Entry e = new Entry();
                e.flags = u16(cd, p + 8);
                e.method = u16(cd, p + 10);
                e.crc = u32(cd, p + 16);
                e.compressedSize = u32(cd, p + 20);
                e.size = u32(cd, p + 24);
                int nameLen = u16(cd, p + 28), extraLen = u16(cd, p + 30),
                        commentLen = u16(cd, p + 32);
                e.externalAttr = u32(cd, p + 38);
                e.localOffset = u32(cd, p + 42);
                if (e.compressedSize == 0xFFFFFFFFL || e.size == 0xFFFFFFFFL
                        || e.localOffset == 0xFFFFFFFFL)
                    throw new ZipFormatException("ZIP64 is not supported");
                if (p + 46 + nameLen + extraLen + commentLen > cd.length)
                    throw new ZipFormatException("bad central directory entry");
                e.rawName = Arrays.copyOfRange(cd, p + 46, p + 46 + nameLen);
                e.name = decodeName(e.rawName, (e.flags & 0x800) != 0);
                zip.entries.add(e);
                p += 46 + nameLen + extraLen + commentLen;
            }
            return zip;
        }

        /** The entry's data, at most {@code limit} bytes; CRC-32 and size checked. */
        byte[] read(Entry e, int limit) throws IOException {
            if ((e.flags & 0x1) != 0)
                throw new ZipFormatException(quote(e.name) + ": encrypted");
            byte[] lh = new byte[30];
            if (e.localOffset + 30 > data.length())
                throw new ZipFormatException(quote(e.name) + ": truncated");
            data.read(e.localOffset, lh, 0, 30);
            if (u32(lh, 0) != 0x04034b50L)
                throw new ZipFormatException(quote(e.name) + ": bad local header");
            int nameLen = u16(lh, 26), extraLen = u16(lh, 28);
            byte[] localName = new byte[nameLen];
            data.read(e.localOffset + 30, localName, 0, nameLen);
            if (!Arrays.equals(localName, e.rawName))
                throw new ZipFormatException("File name in directory " + quote(e.name)
                        + " and header differ");
            long start = e.localOffset + 30 + nameLen + extraLen;
            if (start + e.compressedSize > data.length())
                throw new ZipFormatException(quote(e.name) + ": truncated");
            if (e.size > limit)
                throw new LimitException(quote(e.name) + ": larger than " + limit + " bytes");
            byte[] out;
            if (e.method == METHOD_STORED) {
                if (e.compressedSize != e.size)
                    throw new ZipFormatException(quote(e.name) + ": stored sizes differ");
                out = new byte[(int) e.size];
                data.read(start, out, 0, out.length);
            } else if (e.method == METHOD_DEFLATED) {
                out = inflate(e, start, limit);
            } else {
                throw new ZipFormatException(quote(e.name) + ": compression method "
                        + e.method);
            }
            CRC32 crc = new CRC32();
            crc.update(out, 0, out.length);
            if (crc.getValue() != e.crc)
                throw new ZipFormatException("Bad CRC-32 for file " + quote(e.name));
            return out;
        }

        private byte[] inflate(Entry e, long start, int limit) throws IOException {
            Inflater inf = new Inflater(true);
            try {
                ByteArrayOutputStream bos = new ByteArrayOutputStream(
                        (int) Math.min(e.size, limit) + 16);
                byte[] in = new byte[8192];
                byte[] out = new byte[8192];
                long pos = start, left = e.compressedSize;
                boolean padded = false;
                while (!inf.finished()) {
                    if (inf.needsInput()) {
                        if (left > 0) {
                            int n = (int) Math.min(in.length, left);
                            data.read(pos, in, 0, n);
                            pos += n;
                            left -= n;
                            inf.setInput(in, 0, n);
                        } else if (!padded) {
                            // raw deflate may need one extra byte to finish
                            padded = true;
                            inf.setInput(new byte[1], 0, 1);
                        } else {
                            throw new ZipFormatException(quote(e.name) + ": truncated");
                        }
                    }
                    if (inf.needsDictionary())
                        throw new ZipFormatException(quote(e.name) + ": bad deflate data");
                    int n = inf.inflate(out);
                    bos.write(out, 0, n);
                    if (bos.size() > limit)
                        throw new LimitException(quote(e.name) + ": larger than " + limit
                                + " bytes");
                }
                if (bos.size() != e.size)
                    throw new ZipFormatException(quote(e.name) + ": size differs from "
                            + "the central directory");
                return bos.toByteArray();
            } catch (DataFormatException ex) {
                throw new ZipFormatException(quote(e.name) + ": bad deflate data ("
                        + ex.getMessage() + ")");
            } finally {
                inf.end();
            }
        }

        private static String decodeName(byte[] raw, boolean utf8) throws ZipFormatException {
            if (utf8) {
                try {
                    return StandardCharsets.UTF_8.newDecoder()
                            .onMalformedInput(CodingErrorAction.REPORT)
                            .onUnmappableCharacter(CodingErrorAction.REPORT)
                            .decode(ByteBuffer.wrap(raw)).toString();
                } catch (CharacterCodingException e) {
                    throw new ZipFormatException("entry name is not UTF-8");
                }
            }
            // Without the UTF-8 flag the name is CP437; names the rules accept are ASCII,
            // so any other byte only has to stay distinguishable (ISO-8859-1 keeps it).
            return new String(raw, StandardCharsets.ISO_8859_1);
        }

        private static int u16(byte[] b, int i) {
            return (b[i] & 0xff) | (b[i + 1] & 0xff) << 8;
        }

        private static long u32(byte[] b, int i) {
            return ((long) u16(b, i)) | ((long) u16(b, i + 2)) << 16;
        }
    }
}
