"""Use the tested stable Android Build Tools on fresh Buildozer 1.6.0 runners."""

from typing import Any

from packaging.version import Version

BUILD_TOOLS = Version("36.1.0")


def pin_build_tools(target: Any) -> None:
    # Buildozer 1.6 has no spec option for this. Its newest-version selection
    # normalizes e.g. 38.0.0-rc2 to 38.0.0rc2, an invalid sdkmanager package.
    # Restrict only this process, leaving the installed toolchain untouched.
    available = target._android_list_build_tools_versions

    def stable_versions(self: Any) -> list[Version]:
        if BUILD_TOOLS not in available(self):
            raise RuntimeError(f"Android SDK Build Tools {BUILD_TOOLS} unavailable")
        return [BUILD_TOOLS]

    target._android_list_build_tools_versions = stable_versions


if __name__ == "__main__":
    from buildozer.scripts.client import main
    from buildozer.targets.android import TargetAndroid

    pin_build_tools(TargetAndroid)
    main()
