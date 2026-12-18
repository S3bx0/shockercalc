package pl.smilczarek.refrigerationcalc;

import android.app.Activity;
import android.util.Log;

import com.google.android.ump.ConsentDebugSettings;
import com.google.android.ump.ConsentForm;
import com.google.android.ump.ConsentInformation;
import com.google.android.ump.ConsentRequestParameters;
import com.google.android.ump.FormError;
import com.google.android.ump.UserMessagingPlatform;

/** Owns the Google UMP consent flow used before advertising is initialized. */
final class PrivacyConsentService {
    private static final String TAG = "RefrigerationCalc";

    private final Activity activity;
    private final boolean debugBuild;
    private final Runnable onConsentChanged;

    private volatile ConsentInformation consentInformation;
    private boolean consentRequested;
    private volatile boolean consentUpdateComplete;
    private volatile boolean privacyOptionsShowing;

    PrivacyConsentService(Activity activity, boolean debugBuild, Runnable onConsentChanged) {
        this.activity = activity;
        this.debugBuild = debugBuild;
        this.onConsentChanged = onConsentChanged;
    }

    /** Requests current consent information and displays the required form. */
    void requestConsent() {
        if (privacyOptionsShowing) {
            return;
        }
        if (consentRequested) {
            return;
        }
        consentRequested = true;
        consentUpdateComplete = false;
        ConsentRequestParameters.Builder paramsBuilder =
                new ConsentRequestParameters.Builder();
        if (debugBuild) {
            ConsentDebugSettings debugSettings = new ConsentDebugSettings.Builder(activity)
                    .setDebugGeography(
                            ConsentDebugSettings.DebugGeography.DEBUG_GEOGRAPHY_EEA)
                    .build();
            paramsBuilder.setConsentDebugSettings(debugSettings);
        }
        ConsentRequestParameters params = paramsBuilder.build();

        consentInformation = UserMessagingPlatform.getConsentInformation(activity);
        consentInformation.requestConsentInfoUpdate(
                activity,
                params,
                new ConsentInformation.OnConsentInfoUpdateSuccessListener() {
                    @Override
                    public void onConsentInfoUpdateSuccess() {
                        if (activity.isFinishing() || activity.isDestroyed()) {
                            return;
                        }
                        UserMessagingPlatform.loadAndShowConsentFormIfRequired(
                                activity,
                                new ConsentForm.OnConsentFormDismissedListener() {
                                    @Override
                                    public void onConsentFormDismissed(FormError formError) {
                                        if (formError != null) {
                                            consentRequested = false;
                                            Log.w(TAG, "Consent form error: "
                                                    + formError.getMessage());
                                        }
                                        completeConsentUpdate();
                                    }
                                });
                    }
                },
                new ConsentInformation.OnConsentInfoUpdateFailureListener() {
                    @Override
                    public void onConsentInfoUpdateFailure(FormError formError) {
                        consentRequested = false;
                        Log.w(TAG, "Consent info update failed: "
                                + (formError != null ? formError.getMessage() : "unknown"));
                        completeConsentUpdate();
                    }
                });
    }

    private void completeConsentUpdate() {
        consentUpdateComplete = true;
        onConsentChanged.run();
    }

    boolean canRequestAds() {
        return consentUpdateComplete && !privacyOptionsShowing
                && consentInformation != null && consentInformation.canRequestAds();
    }

    boolean isPrivacyOptionsRequired() {
        return consentInformation != null
                && consentInformation.getPrivacyOptionsRequirementStatus()
                == ConsentInformation.PrivacyOptionsRequirementStatus.REQUIRED;
    }

    void showPrivacyOptionsForm() {
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (privacyOptionsShowing || !isPrivacyOptionsRequired()
                        || activity.isFinishing() || activity.isDestroyed()) {
                    return;
                }
                privacyOptionsShowing = true;
                onConsentChanged.run();
                UserMessagingPlatform.showPrivacyOptionsForm(
                        activity,
                        new ConsentForm.OnConsentFormDismissedListener() {
                            @Override
                            public void onConsentFormDismissed(FormError formError) {
                                if (formError != null) {
                                    Log.w(TAG, "Privacy options error: "
                                            + formError.getMessage());
                                }
                                privacyOptionsShowing = false;
                                onConsentChanged.run();
                            }
                        });
            }
        });
    }
}
