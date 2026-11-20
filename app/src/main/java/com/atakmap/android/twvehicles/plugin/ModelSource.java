package com.atakmap.android.twvehicles.plugin;

import org.json.JSONObject;

import java.io.File;

/**
 * One catalog and its model archives, as registered by {@link PackRegistry}.
 *
 * <p>A source tells the registry where its catalog comes from, where the archives that
 * ATAK loads live on disk and how to restore an archive that is missing or differs from
 * the catalog's SHA-256. The registry does the rest (hash check, registration, aliases,
 * overrides, cleanup) the same way for every source.
 */
interface ModelSource {

    /** Source id: {@code builtin} for the APK assets, otherwise the pack id. */
    String id();

    /** Prepare the source, for example create its folder. False when it cannot be used. */
    boolean open();

    /** The parsed {@code catalog.json}. */
    JSONObject readCatalog() throws Exception;

    /**
     * Version shown in logs, override records and the install summary: the catalog
     * version for {@code builtin}, the pack version for a pack.
     */
    String version(JSONObject catalog);

    /** Folder that holds the archives of one catalog {@code directory}. */
    File modelDir(String directory);

    /**
     * Write a correct copy of an archive to {@code dst}, which is in
     * {@link #modelDir(String)}. False when the source cannot provide it.
     */
    boolean restore(String directory, String fileName, File dst);

    /** Where {@link #restore} reads the archive from, for log messages. */
    String location(String directory, String fileName);

    /** Called once the whole catalog was applied. */
    void applied(String catalogVersion);
}
