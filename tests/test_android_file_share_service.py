from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAVA_DIR = ROOT / "android" / "src" / "pl" / "smilczarek" / "refrigerationcalc"
ACTIVITY = JAVA_DIR / "RefrigerationCalcActivity.java"
SERVICE = JAVA_DIR / "FileShareService.java"


def _compact(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


def test_activity_keeps_thin_pyjnius_file_share_delegate():
    activity = _compact(ACTIVITY)

    assert "private FileShareService fileShareService;" in activity
    assert "fileShareService = new FileShareService(this);" in activity
    assert "fileShare().shareFile(path, mimeType, subject, text);" in activity


def test_activity_no_longer_owns_file_share_implementation():
    activity = ACTIVITY.read_text(encoding="utf-8")

    assert "import android.provider.MediaStore" not in activity
    assert "import java.io.File" not in activity
    assert "Intent.ACTION_SEND" not in activity
    assert "exportToDownloads" not in activity
    assert "StrictMode.setVmPolicy" not in activity
    assert "Intent.EXTRA_STREAM" not in activity
    assert "openOutputStream(" not in activity


def test_private_pdf_provider_is_declared_once_with_narrow_read_scope(tmp_path):
    from xml.etree import ElementTree

    import p4a_hooks

    manifest = tmp_path / "src/main/AndroidManifest.xml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android">'
        '<application></application></manifest>', encoding="utf-8"
    )
    for _ in range(2):
        p4a_hooks._patch_android_manifest(tmp_path)
    providers = ElementTree.parse(manifest).findall("application/provider")
    assert len(providers) == 1
    android = "{http://schemas.android.com/apk/res/android}"
    provider = providers[0]
    assert provider.get(android + "name") == "pl.smilczarek.refrigerationcalc.ReportProvider"
    assert provider.get(android + "authorities") == "${applicationId}.reports"
    assert provider.get(android + "exported") == "false"
    assert provider.get(android + "grantUriPermissions") == "true"
    meta = provider.find("meta-data")
    assert meta.get(android + "name") == "android.support.FILE_PROVIDER_PATHS"
    assert meta.get(android + "resource") == "@xml/report_paths"
    paths = ElementTree.parse(ROOT / "android/res/xml/report_paths.xml").getroot()
    assert [(el.tag, el.get("path")) for el in paths] == [("files-path", "pdf/")]


def test_share_does_not_create_public_copies_or_disable_file_uri_checks():
    service = _compact(SERVICE)
    assert "MediaStore" not in service
    assert "StrictMode" not in service
    assert "Uri.fromFile" not in service
    assert "FileProvider.getUriForFile(" in service
    assert 'activity.getPackageName() + ".reports"' in service
    assert "activity.runOnUiThread(" in service
    assert "Intent.FLAG_GRANT_WRITE_URI_PERMISSION" not in service
    assert "new Intent(Intent.ACTION_SEND)" in service
    assert "Intent.EXTRA_STREAM" in service
    assert "Intent.EXTRA_SUBJECT" in service
    assert "Intent.EXTRA_TEXT" in service
    assert "Intent.FLAG_GRANT_READ_URI_PERMISSION" in service
    assert "activity.startActivity(Intent.createChooser(intent, subject))" in service
