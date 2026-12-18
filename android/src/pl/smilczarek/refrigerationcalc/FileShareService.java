package pl.smilczarek.refrigerationcalc;

import android.app.Activity;
import android.content.ClipData;
import android.content.Intent;
import android.net.Uri;
import android.util.Log;

import androidx.core.content.FileProvider;

import java.io.File;

/** Share the private PDF directly, including on Android 7 through 9. */
final class FileShareService {
    private static final String TAG = "RefrigerationCalc";
    private final Activity activity;

    FileShareService(Activity activity) {
        this.activity = activity;
    }

    void shareFile(String path, String mimeType, String subject, String text) {
        File file = new File(path);
        if (!file.isFile()) {
            throw new IllegalArgumentException("Report unavailable");
        }
        Uri uri = FileProvider.getUriForFile(
                activity, activity.getPackageName() + ".reports", file);
        Intent intent = new Intent(Intent.ACTION_SEND);
        intent.setType(mimeType == null ? "application/pdf" : mimeType);
        intent.putExtra(Intent.EXTRA_STREAM, uri);
        intent.setClipData(ClipData.newRawUri("PDF", uri));
        if (subject != null) {
            intent.putExtra(Intent.EXTRA_SUBJECT, subject);
        }
        if (text != null) {
            intent.putExtra(Intent.EXTRA_TEXT, text);
        }
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        activity.runOnUiThread(() -> {
            try {
                activity.startActivity(Intent.createChooser(intent, subject));
            } catch (RuntimeException error) {
                Log.e(TAG, "Cannot open the share sheet", error);
            }
        });
    }
}
