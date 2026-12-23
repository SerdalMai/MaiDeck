package app.maideck.remote;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;
import java.util.UUID;

public final class UpdateArchiveProvider extends ContentProvider {
    static final String APK_TYPE = "application/vnd.android.package-archive";
    private static final String FILE_NAME = "[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\\.apk";

    static File directory(Context context) {
        return new File(context.getCacheDir(), "maideck-updates");
    }

    static File newArchive(Context context) {
        return new File(directory(context), UUID.randomUUID() + ".apk");
    }

    static Uri share(Context context, File archive) {
        return new Uri.Builder().scheme("content").authority(context.getPackageName() + ".update")
                .appendPath(archive.getName()).build();
    }

    @Override public boolean onCreate() { return true; }
    @Override public String getType(Uri uri) { return APK_TYPE; }

    private File archive(Uri uri) throws FileNotFoundException {
        String fileName = uri.getLastPathSegment();
        if (uri.getPathSegments().size() != 1 || fileName == null || !fileName.matches(FILE_NAME)) {
            throw new FileNotFoundException("Invalid update archive");
        }
        File file = new File(directory(getContext()), fileName);
        if (!file.isFile()) throw new FileNotFoundException(fileName);
        return file;
    }

    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        if (!"r".equals(mode)) throw new FileNotFoundException("Read only");
        return ParcelFileDescriptor.open(archive(uri), ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override public Cursor query(Uri uri, String[] projection, String selection, String[] args, String order) {
        File file;
        try {
            file = archive(uri);
        } catch (FileNotFoundException absent) {
            return null;
        }
        String[] columns = projection == null
                ? new String[] { OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE } : projection;
        MatrixCursor cursor = new MatrixCursor(columns, 1);
        MatrixCursor.RowBuilder row = cursor.newRow();
        for (String column : columns) {
            if (OpenableColumns.DISPLAY_NAME.equals(column)) row.add("MAI-DECK.apk");
            else if (OpenableColumns.SIZE.equals(column)) row.add(file.length());
            else row.add(null);
        }
        return cursor;
    }

    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri uri, ContentValues values, String selection, String[] args) {
        throw new UnsupportedOperationException();
    }
    @Override public int delete(Uri uri, String selection, String[] args) { throw new UnsupportedOperationException(); }
}
