from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAVA_DIR = ROOT / "android" / "src" / "pl" / "smilczarek" / "refrigerationcalc"
ACTIVITY = JAVA_DIR / "RefrigerationCalcActivity.java"
SERVICE = JAVA_DIR / "PrivacyConsentService.java"


def _compact(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


def test_activity_keeps_thin_pyjnius_privacy_delegates():
    activity = _compact(ACTIVITY)

    assert "private volatile PrivacyConsentService privacyConsentService;" in activity
    assert "privacyConsent().requestConsent();" in activity
    assert "return privacyConsent().isPrivacyOptionsRequired();" in activity
    assert "privacyConsent().showPrivacyOptionsForm();" in activity
    assert "() -> advertising().onConsentChanged()" in activity


def test_activity_no_longer_owns_ump_implementation():
    activity = ACTIVITY.read_text(encoding="utf-8")

    assert "import com.google.android.ump" not in activity
    assert "ConsentInformation consentInformation" not in activity
    assert "requestConsentThenInitAds" not in activity
    assert "maybeInitializeAdsAfterConsent" not in activity
    assert len(activity.splitlines()) < 1100


def test_privacy_service_preserves_consent_request_contract():
    service = SERVICE.read_text(encoding="utf-8")

    assert "final class PrivacyConsentService" in service
    assert "ConsentDebugSettings.DebugGeography.DEBUG_GEOGRAPHY_EEA" in service
    assert "requestConsentInfoUpdate(" in service
    assert "loadAndShowConsentFormIfRequired(" in service
    assert "consentInformation.canRequestAds()" in service
    assert "onConsentChanged.run();" in service
    assert 'Log.w(TAG, "Consent form error: "' in service
    assert 'Log.w(TAG, "Consent info update failed: "' in service


def test_privacy_service_preserves_options_form_contract():
    service = SERVICE.read_text(encoding="utf-8")

    assert "ConsentInformation.PrivacyOptionsRequirementStatus.REQUIRED" in service
    assert "activity.runOnUiThread(" in service
    assert "UserMessagingPlatform.showPrivacyOptionsForm(" in service
    assert 'Log.w(TAG, "Privacy options error: "' in service


def test_ump_is_requested_once_and_eligibility_reaches_advertising():
    service = _compact(SERVICE)

    assert "if (consentRequested)" in service
    assert service.index("consentRequested = true;") < service.index(
        ".requestConsentInfoUpdate("
    )
    assert "consentUpdateComplete && !privacyOptionsShowing" in service
    assert "consentInformation.canRequestAds()" in service
    assert service.count("completeConsentUpdate();") == 2


def test_failed_consent_request_can_retry_on_resume():
    service = _compact(SERVICE)
    failure = service.split("void onConsentInfoUpdateFailure(", 1)[1]
    assert failure.index("consentRequested = false;") < failure.index("completeConsentUpdate();")
    resume = _compact(ACTIVITY).split("protected void onResume()", 1)[1].split("}", 1)[0]
    assert "initializeAds();" in resume


def test_privacy_options_suspend_existing_ad_requests_until_dismissed():
    service = _compact(SERVICE)
    options = service.split("void showPrivacyOptionsForm()", 1)[1]

    assert "privacyOptionsShowing = true; onConsentChanged.run();" in options
    assert options.index("privacyOptionsShowing = true;") < options.index(
        "UserMessagingPlatform.showPrivacyOptionsForm("
    )
    assert "privacyOptionsShowing = false; onConsentChanged.run();" in options
