import re
from pathlib import Path

import pytest

import p4a_hooks

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "android" / "refrigeration-r8.pro"
GRADLE_TEMPLATE = """buildscript {
    dependencies { classpath 'com.android.tools.build:gradle:8.11.0' }
}
apply plugin: 'com.android.application'
android { buildTypes { debug {} release {} } }
"""


@pytest.mark.parametrize("initial_flag", [None, "0", "1"])
def test_r8_release_opt_in_is_idempotent(tmp_path, monkeypatch, initial_flag):
    if initial_flag is None:
        monkeypatch.delenv("REFRIGERATION_R8", raising=False)
    else:
        monkeypatch.setenv("REFRIGERATION_R8", initial_flag)
    gradle = tmp_path / "build.gradle"
    gradle.write_text(GRADLE_TEMPLATE, encoding="utf-8")
    library = tmp_path / "library"
    library.mkdir()
    library_gradle = library / "build.gradle"
    library_source = GRADLE_TEMPLATE.replace("com.android.application", "com.android.library")
    library_gradle.write_text(library_source, encoding="utf-8")

    p4a_hooks._patch_release_gradle_diagnostics(tmp_path)

    configured = gradle.read_text(encoding="utf-8")
    staged_rules = tmp_path / RULES.name
    assert "System.getenv('REFRIGERATION_R8') == '1'" in configured
    assert "minifyEnabled = refrigerationR8" in configured
    assert "getDefaultProguardFile('proguard-android-optimize.txt')" in configured
    assert f"'{RULES.name}'" in configured
    assert "shrinkResources false" in configured
    assert "debugSymbolLevel 'SYMBOL_TABLE'" in configured
    assert staged_rules.exists() is (initial_flag == "1")
    assert library_gradle.read_text(encoding="utf-8") == library_source
    assert not (library / RULES.name).exists()

    monkeypatch.setenv("REFRIGERATION_R8", "1")
    p4a_hooks._patch_release_gradle_diagnostics(tmp_path)

    assert gradle.read_text(encoding="utf-8") == configured
    assert staged_rules.read_bytes() == RULES.read_bytes()


def test_r8_upgrades_previously_generated_release_config(tmp_path, monkeypatch):
    monkeypatch.setenv("REFRIGERATION_R8", "1")
    gradle = tmp_path / "build.gradle"
    gradle.write_text(
        GRADLE_TEMPLATE
        + """
// Refrigeration Calc release diagnostics (patched by p4a_hooks.py).
android {
    buildTypes {
        release {
            ndk { debugSymbolLevel 'SYMBOL_TABLE' }
            // The p4a/Kivy release is not R8-obfuscated in this line.
            minifyEnabled false
            shrinkResources false
        }
    }
}
""",
        encoding="utf-8",
    )

    p4a_hooks._patch_release_gradle_diagnostics(tmp_path)

    configured = gradle.read_text(encoding="utf-8")
    assert configured.count("Refrigeration Calc release diagnostics") == 1
    assert configured.count("minifyEnabled") == 1
    assert "minifyEnabled = refrigerationR8" in configured
    assert (tmp_path / RULES.name).read_bytes() == RULES.read_bytes()


def test_r8_fails_if_generated_application_gradle_is_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("REFRIGERATION_R8", "1")

    with pytest.raises(RuntimeError, match="Android application build.gradle"):
        p4a_hooks._patch_release_gradle_diagnostics(tmp_path)


def test_r8_rules_preserve_names_used_in_python_and_native_code():
    rules = RULES.read_text(encoding="utf-8")
    bridge = (ROOT / "tpof" / "mobile" / "android_bridge.py").read_text(encoding="utf-8")
    activity = re.search(r'cast\(\s*"([\w.]+)"', bridge)

    assert activity is not None
    assert f"-keep class {activity.group(1)} {{ public <methods>; }}" in rules
    for package in ("org.kivy.android", "org.libsdl.app", "org.renpy.android"):
        assert f"-keep class {package}.** {{ *; }}" in rules
    assert "-keep class org.jnius.NativeInvocationHandler { *; }" in rules
