"""Hooki python-for-android dla buildu Androida.

Problem: ``fonttools`` ma OPCJONALNE rozszerzenia Cython (np.
``fontTools/misc/bezierTools.so``). p4a instaluje fonttools hostowym pipem,
więc te rozszerzenia kompilują się dla architektury HOSTA CI (x86_64), a nie
dla telefonu (arm64). Na urządzeniu ``dlopen`` takiego ``.so`` pada:

    bezierTools.so is for EM_X86_64 (62) instead of EM_AARCH64 (183)

Rozwiązanie: usuwamy wszystkie ``.so`` należące do fonttools z bundla zanim
zostanie spakowany. fonttools działa wtedy w czystym Pythonie (nieco wolniej,
ale w pełni poprawnie) — fpdf2 generuje PDF bez problemu.
"""

import gzip
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile

FIREBASE_PACKAGE = "pl.smilczarek.refrigerationcalc"
DEFAULT_ANDROID_ABIS = ("arm64-v8a",)
ALLOWED_ANDROID_ABIS = frozenset({"arm64-v8a", "x86_64"})
DEFAULT_FIREBASE_CONFIG = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    ".firebase",
    "google-services.json",
)


def _resolve_android_abis(build_arch=None):
    """Zwraca zweryfikowane ABI aktywnego buildu.

    Produkcja pozostaje domyslnie arm64. Workflow diagnostyczny moze jawnie
    ustawic ``BUILD_ARCH=x86_64``, aby filtr Gradle nie usunal runtime p4a
    przeznaczonego dla emulatora.
    """
    raw_value = build_arch
    if raw_value is None:
        raw_value = os.environ.get("BUILD_ARCH", "")
    requested = tuple(
        dict.fromkeys(
            part.strip()
            for part in re.split(r"[,\s]+", raw_value)
            if part.strip()
        )
    )
    if not requested:
        return DEFAULT_ANDROID_ABIS

    unsupported = sorted(set(requested) - ALLOWED_ANDROID_ABIS)
    if unsupported:
        raise RuntimeError(
            "Niedozwolone Android ABI w BUILD_ARCH: " + ", ".join(unsupported)
        )
    return requested


def _resolve_firebase_config(config_path=None):
    candidates = [
        config_path,
        os.environ.get("FIREBASE_GOOGLE_SERVICES_JSON"),
        DEFAULT_FIREBASE_CONFIG,
        os.path.join(os.getcwd(), ".firebase", "google-services.json"),
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return os.path.abspath(candidate)
    return os.path.abspath(
        config_path
        or os.environ.get("FIREBASE_GOOGLE_SERVICES_JSON")
        or DEFAULT_FIREBASE_CONFIG
    )

def _strip_fonttools_native(*roots):
    """Usuwa pliki .so z katalogów fonttools we wskazanych korzeniach."""
    seen = set()
    removed = 0
    for root in roots:
        if not root:
            continue
        root = os.path.abspath(root)
        if root in seen or not os.path.isdir(root):
            continue
        seen.add(root)
        for dirpath, _dirnames, filenames in os.walk(root):
            low = dirpath.replace("\\", "/").lower()
            if "fonttools" not in low:
                continue
            for name in filenames:
                if name.endswith(".so"):
                    target = os.path.join(dirpath, name)
                    try:
                        os.remove(target)
                        removed += 1
                        print("[p4a hook] usunieto fonttools .so:", target)
                    except OSError as exc:  # pragma: no cover - build only
                        print("[p4a hook] nie udalo sie usunac:", target, exc)
    print("[p4a hook] usunieto plikow fonttools .so:", removed)


def _strip_python_bundle_payload(*roots):
    """Usuwa z libpybundle pliki fontTools zbędne na Androidzie.

    Rozszerzenia ``.so`` są kompilowane dla hosta CI, a źródła ``.c`` służą
    wyłącznie do ich budowania. FPDF korzysta na Androidzie z implementacji
    czysto-pythonowej, więc oba typy można usunąć przed podpisaniem paczki.
    """
    processed = set()
    removed_files = 0
    removed_bytes = 0
    for path in _iter_files("libpybundle.so", *roots):
        real_path = os.path.realpath(path)
        if real_path in processed:
            continue
        processed.add(real_path)
        try:
            with open(path, "rb") as fh:
                payload = fh.read()
            if not payload.startswith(b"\x1f\x8b"):
                continue
            raw_tar = gzip.decompress(payload)
            source = tarfile.open(fileobj=io.BytesIO(raw_tar), mode="r:")
        except (OSError, EOFError, tarfile.TarError):
            continue

        output = io.BytesIO()
        changed = False
        with source, tarfile.open(fileobj=output, mode="w") as target:
            for member in source.getmembers():
                normalized = member.name.replace("\\", "/").lower()
                remove = (
                    "/fonttools/" in normalized
                    and normalized.endswith((".c", ".so"))
                )
                if remove and member.isfile():
                    removed_files += 1
                    removed_bytes += member.size
                    changed = True
                    continue
                fileobj = source.extractfile(member) if member.isfile() else None
                target.addfile(member, fileobj)

        if not changed:
            continue
        compressed = gzip.compress(output.getvalue(), compresslevel=9, mtime=0)
        temp_path = path + ".optimized"
        with open(temp_path, "wb") as fh:
            fh.write(compressed)
        os.replace(temp_path, path)
        print(
            "[p4a hook] odchudzono libpybundle:",
            path,
            len(payload),
            "->",
            len(compressed),
        )
    print(
        "[p4a hook] usunieto z libpybundle:",
        removed_files,
        "plikow,",
        removed_bytes,
        "bajtow",
    )


def _candidate_roots(toolchain):
    roots = [os.getcwd()]
    ctx = getattr(toolchain, "ctx", None)
    for obj in (toolchain, ctx):
        for attr in ("dist_dir", "build_dir", "_build_dir"):
            roots.append(getattr(obj, attr, None))
    roots.append(os.path.join(os.getcwd(), ".buildozer"))
    return roots


def _iter_files(filename, *roots):
    seen = set()
    for root in roots:
        if not root:
            continue
        root = os.path.abspath(root)
        if root in seen or not os.path.isdir(root):
            continue
        seen.add(root)
        for dirpath, _dirnames, filenames in os.walk(root):
            if filename in filenames:
                yield os.path.join(dirpath, filename)


def _patch_android_manifest(*roots):
    """Usuwa ograniczenia orientacji/resize z wygenerowanego Manifestu."""
    patched = 0
    for path in _iter_files("AndroidManifest.xml", *roots):
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue

        original = text
        if (
            path.replace("\\", "/").endswith("/src/main/AndroidManifest.xml")
            and "pl.smilczarek.refrigerationcalc.ReportProvider" not in text
        ):
            provider = """
        <provider android:name="pl.smilczarek.refrigerationcalc.ReportProvider"
            android:authorities="${applicationId}.reports"
            android:exported="false" android:grantUriPermissions="true">
            <meta-data android:name="android.support.FILE_PROVIDER_PATHS"
                android:resource="@xml/report_paths" />
        </provider>
    """
            text = text.replace("</application>", provider + "</application>", 1)
        text = re.sub(r'\s+android:screenOrientation="[^"]*"', "", text)
        text = re.sub(r'\s+android:(?:max|min)AspectRatio="[^"]*"', "", text)
        text = re.sub(r'android:resizeableActivity="false"', 'android:resizeableActivity="true"', text)

        if "android:resizeableActivity=" not in text:
            text = re.sub(
                r"(<application\b)",
                r'\1 android:resizeableActivity="true"',
                text,
                count=1,
            )

        if text != original:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
            patched += 1
            print("[p4a hook] zaktualizowano AndroidManifest:", path)
    print("[p4a hook] zaktualizowanych Manifestow:", patched)


def _patch_cleartext_policy(*roots):
    """Jawnie blokuje nieszyfrowany ruch w glownym manifeście aplikacji."""
    patched = 0
    for path in _iter_files("AndroidManifest.xml", *roots):
        normalized = path.replace("\\", "/").lower()
        if "/src/main/androidmanifest.xml" not in normalized:
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        if "<application" not in text:
            continue

        if re.search(r'android:usesCleartextTraffic="[^"]*"', text):
            updated = re.sub(
                r'android:usesCleartextTraffic="[^"]*"',
                'android:usesCleartextTraffic="false"',
                text,
                count=1,
            )
        else:
            updated = re.sub(
                r"(<application\b)",
                r'\1 android:usesCleartextTraffic="false"',
                text,
                count=1,
            )
        if updated == text:
            continue
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(updated)
        patched += 1
        print("[p4a hook] zablokowano cleartext traffic:", path)
    print("[p4a hook] manifestow z blokada cleartext:", patched)
    return patched


def _patch_firebase_init_provider(*roots):
    """Usuwa automatyczny start Firebase i Mobile Ads z manifestu aplikacji.

    Firebase i Mobile Ads maja byc inicjalizowane recznie dopiero po zgodzie.
    Dyrektywa ``tools:node=remove`` jest dodawana do glownego manifestu przed
    scaleniem manifestow zaleznosci przez Gradle.
    """
    providers = (
        "com.google.firebase.provider.FirebaseInitProvider",
        "com.google.android.gms.ads.MobileAdsInitProvider",
    )
    patched = 0
    for path in _iter_files("AndroidManifest.xml", *roots):
        normalized = path.replace("\\", "/").lower()
        if "/src/main/androidmanifest.xml" not in normalized:
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        if "<application" not in text or "</application>" not in text:
            continue

        updated = text
        if "xmlns:tools=" not in updated:
            updated, count = re.subn(
                r"(<manifest\b)",
                r'\1 xmlns:tools="http://schemas.android.com/tools"',
                updated,
                count=1,
            )
            if not count:
                continue
        removals = []
        for provider in providers:
            marker = f"Refrigeration Calc remove auto-init provider: {provider}"
            if marker in updated:
                continue
            removals.append(
                f"""
        <!-- {marker}; explicit consent-controlled startup. -->
        <provider
            android:name="{provider}"
            tools:node="remove" />
"""
            )
        if not removals:
            continue
        updated = updated.replace(
            "</application>", "".join(removals) + "    </application>", 1
        )
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(updated)
        patched += 1
        print("[p4a hook] usunieto automatyczne providery SDK:", path)
    print("[p4a hook] manifestow SDK opt-in:", patched)
    return patched


def _patch_python_activity_orientation(*roots):
    """Usuwa odziedziczona blokade orientacji z launchera p4a.

    Zwykla aplikacja nie korzysta z galezi ``org.kivy.LAUNCH``, ale skaner
    Google Play analizuje bytecode i wykrywa tam ``setRequestedOrientation``.
    Android 16 ignoruje to ograniczenie na duzych ekranach, dlatego usuwamy je
    jeszcze przed kompilacja Javy.
    """
    orientation_block = re.compile(
        r"""
        \s*if\s*\(p\s*!=\s*null\)\s*\{\s*
        if\s*\(p\.landscape\)\s*\{\s*
        setRequestedOrientation\(ActivityInfo\.SCREEN_ORIENTATION_LANDSCAPE\);\s*
        \}\s*else\s*\{\s*
        setRequestedOrientation\(ActivityInfo\.SCREEN_ORIENTATION_PORTRAIT\);\s*
        \}\s*
        \}
        """,
        re.VERBOSE,
    )
    patched = 0
    for path in _iter_files("PythonActivity.java", *roots):
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue

        updated, replacements = orientation_block.subn("", text)
        if not replacements:
            continue
        if "ActivityInfo." not in updated:
            updated = re.sub(
                r"^import android\.content\.pm\.ActivityInfo;\s*\n",
                "",
                updated,
                flags=re.MULTILINE,
            )
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(updated)
        patched += 1
        print("[p4a hook] usunieto blokade orientacji:", path)
    print("[p4a hook] zaktualizowanych PythonActivity:", patched)


def _patch_release_gradle_diagnostics(*roots):
    """Configure release symbols and opt-in DEX optimization."""
    marker = "Refrigeration Calc release diagnostics"
    rules_name = "refrigeration-r8.pro"
    rules_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "android", rules_name)
    enable_r8 = os.environ.get("REFRIGERATION_R8") == "1"
    previous_minify = (
        "            // The p4a/Kivy release is not R8-obfuscated in this line.\n"
        "            minifyEnabled false"
    )
    r8_settings = f"""            def refrigerationR8 = System.getenv('REFRIGERATION_R8') == '1'
            minifyEnabled = refrigerationR8
            if (refrigerationR8) {{
                proguardFiles getDefaultProguardFile('proguard-android-optimize.txt'),
                    file('{rules_name}')
            }}"""
    snippet = f"""

// {marker} (patched by p4a_hooks.py).
android {{
    buildTypes {{
        release {{
            // Include native symbol table in AAB for Google Play Android vitals.
            ndk {{
                debugSymbolLevel 'SYMBOL_TABLE'
            }}
{r8_settings}
            shrinkResources false
        }}
    }}
}}
"""
    patched = 0
    configured = 0
    for path in _iter_files("build.gradle", *roots):
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue

        if "com.android.application" not in text or "android {" not in text:
            continue

        if marker in text:
            updated = text.replace(previous_minify, r8_settings, 1)
        else:
            updated = text.rstrip() + snippet + "\n"

        if enable_r8 and r8_settings in updated:
            shutil.copyfile(rules_path, os.path.join(os.path.dirname(path), rules_name))
            configured += 1

        if updated != text:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(updated)
            patched += 1
            print("[p4a hook] zaktualizowano build.gradle diagnostics:", path)
    if enable_r8 and not configured:
        raise RuntimeError("Unable to configure R8 in the generated Android application build.gradle")
    print("[p4a hook] zaktualizowanych build.gradle diagnostics:", patched)


def _patch_android_abi_filters(*roots, build_arch=None):
    """Ogranicza natywne biblioteki zaleznosci do ABI budowanego przez p4a.

    ``android.archs`` steruje kompilacja runtime p4a, ale AAR-y zaleznosci moga
    nadal wniesc biblioteki dla innych ABI. App Bundle uznalby wtedy te ABI za
    obslugiwane, mimo braku Pythona i SDL. Filtr Gradle musi wiec odpowiadac
    architekturom z ``buildozer.spec``.
    """
    marker = "Refrigeration Calc supported ABIs"
    active_abis = _resolve_android_abis(build_arch)
    quoted_abis = ", ".join(repr(abi) for abi in active_abis)
    snippet = f"""

// {marker} (patched by p4a_hooks.py).
android {{
    defaultConfig {{
        ndk {{
            // Drop native libraries contributed by AARs for unsupported ABIs.
            abiFilters.clear()
            abiFilters {quoted_abis}
        }}
    }}
}}
"""
    patched = 0
    for path in _iter_files("build.gradle", *roots):
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue

        if marker in text:
            continue
        if (
            "com.android.application" not in text
            or "com.android.tools.build:gradle" not in text
            or "android {" not in text
        ):
            continue

        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text.rstrip() + snippet + "\n")
        patched += 1
        print("[p4a hook] ograniczono ABI w build.gradle:", path)
    print("[p4a hook] zaktualizowanych filtrow ABI:", patched)
    return patched


def _firebase_config_matches_package(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, TypeError):
        return False
    for client in data.get("client", []):
        package = (
            client.get("client_info", {})
            .get("android_client_info", {})
            .get("package_name")
        )
        if package == FIREBASE_PACKAGE:
            return True
    return False


def _patch_firebase_gradle(*roots, config_path=None):
    """Konfiguruje pluginy Firebase tylko gdy dostarczono poprawny JSON."""
    config_path = _resolve_firebase_config(config_path)
    if not os.path.isfile(config_path):
        print("[p4a hook] Firebase wylaczony: brak google-services.json")
        return 0
    if not _firebase_config_matches_package(config_path):
        raise RuntimeError(
            "google-services.json nie zawiera pakietu " + FIREBASE_PACKAGE
        )

    marker = "Refrigeration Calc Firebase plugins"
    patched = 0
    for path in _iter_files("build.gradle", *roots):
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        if "com.android.application" not in text or "android {" not in text:
            continue

        updated = text
        if marker not in updated:
            with_classpath, classpath_count = re.subn(
                r"(?P<agp>\s*classpath\s+['\"]com\.android\.tools\.build:gradle:[^'\"]+['\"])",
                (
                    r"\g<agp>\n"
                    "        // " + marker + "\n"
                    "        classpath 'com.google.gms:google-services:4.5.0'\n"
                    "        classpath 'com.google.firebase:firebase-crashlytics-gradle:3.0.7'"
                ),
                text,
                count=1,
            )
            updated, plugin_count = re.subn(
                r"(apply plugin:\s*['\"]com\.android\.application['\"])",
                (
                    r"\1\n"
                    "apply plugin: 'com.google.gms.google-services'\n"
                    "apply plugin: 'com.google.firebase.crashlytics'"
                ),
                with_classpath,
                count=1,
            )
            if not classpath_count or not plugin_count:
                print(
                    "[p4a hook] pominieto pomocniczy build.gradle Firebase:",
                    path,
                )
                continue

        target_config = os.path.join(os.path.dirname(path), "google-services.json")
        shutil.copyfile(config_path, target_config)
        if updated != text:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(updated)
        patched += 1
        print("[p4a hook] skonfigurowano Firebase w:", path)
    if not patched:
        raise RuntimeError("Nie znaleziono glownego build.gradle aplikacji Firebase")
    print("[p4a hook] skonfigurowanych projektow Firebase:", patched)
    return patched


def _append_env_flag(name, flag):
    current = os.environ.get(name, "")
    if flag not in current:
        os.environ[name] = (current + " " + flag).strip()


def _set_16kb_build_flags():
    """Probuje wymusic 16 KB LOAD alignment dla bibliotek budowanych przez p4a."""
    ld_flag = "-Wl,-z,max-page-size=16384"
    c_flag = "-Dban_ALooper_pollAll=ALooper_pollOnce"
    warn_flags = "-Wno-error -Wno-cast-function-type-strict -Wno-cast-function-type"

    for name in ("LDFLAGS", "APP_LDFLAGS"):
        _append_env_flag(name, ld_flag)
    _append_env_flag("CFLAGS", c_flag)
    _append_env_flag("CFLAGS", warn_flags)
    _append_env_flag("CXXFLAGS", warn_flags)

    print("[p4a hook] LDFLAGS:", os.environ.get("LDFLAGS", ""))
    print("[p4a hook] APP_LDFLAGS:", os.environ.get("APP_LDFLAGS", ""))


def before_apk_build(toolchain):
    _set_16kb_build_flags()
    # Buildozer stages --private separately. Run before p4a creates private.tar
    # for both APK and AAB, with the project on the module search path.
    subprocess.run(
        [sys.executable, "-m", "tools.android_catalog", "--stage", toolchain.args.private],
        cwd=os.path.dirname(os.path.abspath(__file__)),
        check=True,
    )


def after_apk_build(toolchain):
    # Bundle _python_bundle jest juz utworzony na tym etapie.
    _strip_fonttools_native(*_candidate_roots(toolchain))


def before_apk_assemble(toolchain):
    # Ostatni moment przed gradle (bezpiecznik).
    roots = _candidate_roots(toolchain)
    _set_16kb_build_flags()
    _patch_android_manifest(*roots)
    _patch_cleartext_policy(*roots)
    _patch_firebase_init_provider(*roots)
    _patch_python_activity_orientation(*roots)
    _patch_firebase_gradle(*roots)
    _patch_android_abi_filters(*roots)
    _patch_release_gradle_diagnostics(*roots)
    _strip_fonttools_native(*roots)
    _strip_python_bundle_payload(*roots)
