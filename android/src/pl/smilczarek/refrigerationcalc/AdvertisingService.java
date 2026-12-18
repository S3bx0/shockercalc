package pl.smilczarek.refrigerationcalc;

import android.app.Activity;
import android.content.SharedPreferences;
import android.util.DisplayMetrics;
import android.util.Log;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.FrameLayout;

import com.google.android.gms.ads.AdRequest;
import com.google.android.gms.ads.AdSize;
import com.google.android.gms.ads.AdView;
import com.google.android.gms.ads.FullScreenContentCallback;
import com.google.android.gms.ads.LoadAdError;
import com.google.android.gms.ads.MobileAds;
import com.google.android.gms.ads.OnUserEarnedRewardListener;
import com.google.android.gms.ads.rewarded.RewardItem;
import com.google.android.gms.ads.rewarded.RewardedAd;
import com.google.android.gms.ads.rewarded.RewardedAdLoadCallback;

import java.util.function.BooleanSupplier;

/** Owns AdMob banner and rewarded-ad state for the Android activity. */
final class AdvertisingService {
    interface NoAdsProvider {
        boolean isNoAdsActive();
    }

    private static final String TAG = "RefrigerationCalc";
    private static final String LIVE_BANNER_AD_UNIT_ID =
            "ca-app-pub-7481054652344026/5599859341";
    private static final String LIVE_BANNER_VALVES_AD_UNIT_ID =
            "ca-app-pub-7481054652344026/6303778370";
    private static final String LIVE_BANNER_LABOR_AD_UNIT_ID =
            "ca-app-pub-7481054652344026/8198860699";
    private static final String TEST_BANNER_AD_UNIT_ID =
            "ca-app-pub-3940256099942544/9214589741";
    private static final String LIVE_REWARDED_AD_UNIT_ID =
            "ca-app-pub-7481054652344026/1548239161";
    private static final String LIVE_REWARDED_VALVES_AD_UNIT_ID =
            "ca-app-pub-7481054652344026/1060900411";
    private static final String LIVE_REWARDED_LABOR_AD_UNIT_ID =
            "ca-app-pub-7481054652344026/7623346864";
    private static final String TEST_REWARDED_AD_UNIT_ID =
            "ca-app-pub-3940256099942544/5224354917";
    private static final String PREF_PENDING_REWARD_TOKENS = "pending_reward_tokens";
    private static final String PREF_ACKNOWLEDGED_REWARD_ID = "acknowledged_reward_id";
    private static final Object REWARD_LOCK = new Object();

    private final Activity activity;
    private final SharedPreferences preferences;
    private final boolean debugBuild;
    private final NoAdsProvider noAdsProvider;
    private final BooleanSupplier consentProvider;

    private AdView bannerAdView;
    private FrameLayout bannerContainer;
    private volatile RewardedAd rewardedAd;
    private boolean rewardedLoading;
    private int rewardedGeneration;
    private boolean adsInitializing;
    private volatile boolean adsInitialized;
    private volatile boolean destroyed;
    private volatile int bannerHeightDp;
    private volatile String activeAdTab = "freezing";

    AdvertisingService(
            Activity activity,
            SharedPreferences preferences,
            boolean debugBuild,
            NoAdsProvider noAdsProvider,
            BooleanSupplier consentProvider) {
        this.activity = activity;
        this.preferences = preferences;
        this.debugBuild = debugBuild;
        this.noAdsProvider = noAdsProvider;
        this.consentProvider = consentProvider;
    }

    private boolean isAdRequestAllowed() {
        return !destroyed && !activity.isFinishing() && !activity.isDestroyed()
                && !noAdsProvider.isNoAdsActive() && consentProvider.getAsBoolean();
    }

    private boolean canLoadAds() {
        return adsInitialized && isAdRequestAllowed();
    }

    private void startMobileAdsSdk() {
        if (!isAdRequestAllowed()) {
            return;
        }
        if (adsInitialized) {
            attachBanner();
            loadRewardedAd();
            return;
        }
        if (adsInitializing) {
            return;
        }
        adsInitializing = true;
        new Thread(() -> {
            if (!isAdRequestAllowed()) {
                activity.runOnUiThread(() -> {
                    adsInitializing = false;
                    startMobileAdsSdk();
                });
                return;
            }
            try {
                MobileAds.initialize(activity, status -> activity.runOnUiThread(() -> {
                    adsInitializing = false;
                    adsInitialized = true;
                    attachBanner();
                    loadRewardedAd();
                }));
            } catch (RuntimeException error) {
                activity.runOnUiThread(() -> adsInitializing = false);
                Log.w(TAG, "Mobile Ads initialization failed.", error);
            }
        }).start();
    }

    private void attachBanner() {
        if (!canLoadAds() || bannerAdView != null) {
            return;
        }

        ViewGroup root = activity.findViewById(android.R.id.content);
        if (root == null) {
            Log.w(TAG, "Cannot attach banner: root content view is null.");
            return;
        }

        bannerContainer = new FrameLayout(activity);
        FrameLayout.LayoutParams containerParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        containerParams.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;

        bannerAdView = new AdView(activity);
        bannerAdView.setAdUnitId(getBannerAdUnitId());
        AdSize bannerAdSize = getAdSize();
        bannerAdView.setAdSize(bannerAdSize);
        bannerHeightDp = bannerAdSize.getHeight();

        bannerContainer.addView(bannerAdView);
        root.addView(bannerContainer, containerParams);

        if (!canLoadAds()) {
            hideBanner();
            return;
        }
        bannerAdView.loadAd(new AdRequest.Builder().build());
        Log.i(TAG, "AdMob banner requested. Debug test ads: " + debugBuild);
    }

    private void hideBanner() {
        bannerHeightDp = 0;
        if (bannerAdView != null) {
            bannerAdView.destroy();
            bannerAdView = null;
        }
        if (bannerContainer != null) {
            ViewGroup parent = (ViewGroup) bannerContainer.getParent();
            if (parent != null) {
                parent.removeView(bannerContainer);
            }
            bannerContainer = null;
        }
    }

    private String getBannerAdUnitId() {
        if (debugBuild) {
            return TEST_BANNER_AD_UNIT_ID;
        }
        if ("valves".equals(activeAdTab)) {
            return LIVE_BANNER_VALVES_AD_UNIT_ID;
        }
        if ("labor".equals(activeAdTab)) {
            return LIVE_BANNER_LABOR_AD_UNIT_ID;
        }
        return LIVE_BANNER_AD_UNIT_ID;
    }

    private String getRewardedAdUnitId() {
        if (debugBuild) {
            return TEST_REWARDED_AD_UNIT_ID;
        }
        if ("valves".equals(activeAdTab)) {
            return LIVE_REWARDED_VALVES_AD_UNIT_ID;
        }
        if ("labor".equals(activeAdTab)) {
            return LIVE_REWARDED_LABOR_AD_UNIT_ID;
        }
        return LIVE_REWARDED_AD_UNIT_ID;
    }

    private String normalizeAdTab(final String tab) {
        if ("valves".equals(tab)) {
            return "valves";
        }
        if ("labor".equals(tab)) {
            return "labor";
        }
        return "freezing";
    }

    void setActiveAdTab(final String tab) {
        activity.runOnUiThread(() -> {
            String normalized = normalizeAdTab(tab);
            if (normalized.equals(activeAdTab)) {
                return;
            }
            activeAdTab = normalized;
            clearAds();
            attachBanner();
            loadRewardedAd();
        });
    }

    private void loadRewardedAd() {
        if (!canLoadAds() || rewardedAd != null || rewardedLoading) {
            return;
        }
        int requestGeneration = rewardedGeneration;
        rewardedLoading = true;
        RewardedAd.load(
                activity,
                getRewardedAdUnitId(),
                new AdRequest.Builder().build(),
                new RewardedAdLoadCallback() {
                    @Override
                    public void onAdLoaded(RewardedAd ad) {
                        rewardedLoading = false;
                        if (requestGeneration != rewardedGeneration) {
                            loadRewardedAd();
                            return;
                        }
                        if (canLoadAds()) {
                            rewardedAd = ad;
                            Log.i(TAG, "Rewarded ad loaded. Debug test ads: " + debugBuild);
                        }
                    }

                    @Override
                    public void onAdFailedToLoad(LoadAdError error) {
                        rewardedLoading = false;
                        if (requestGeneration != rewardedGeneration) {
                            loadRewardedAd();
                        } else {
                            Log.w(TAG, "Rewarded ad failed to load: " + error.getMessage());
                        }
                    }
                });
    }

    boolean isRewardedAdReady() {
        // This bridge is queried when the user requests a reward. Retry a
        // failed load on the UI thread, without showing an ad asynchronously.
        if (rewardedAd == null) {
            activity.runOnUiThread(this::startMobileAdsSdk);
        }
        return canLoadAds() && rewardedAd != null;
    }

    void showRewardedAd() {
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (!canLoadAds()) {
                    return;
                }
                if (rewardedAd == null) {
                    Log.w(TAG, "Rewarded ad requested but not ready.");
                    loadRewardedAd();
                    return;
                }
                final RewardedAd ad = rewardedAd;
                rewardedAd = null;
                ad.setFullScreenContentCallback(new FullScreenContentCallback() {
                    @Override
                    public void onAdDismissedFullScreenContent() {
                        loadRewardedAd();
                    }

                    @Override
                    public void onAdFailedToShowFullScreenContent(
                            com.google.android.gms.ads.AdError adError) {
                        Log.w(TAG, "Rewarded ad failed to show: " + adError.getMessage());
                        loadRewardedAd();
                    }
                });
                ad.show(activity, new OnUserEarnedRewardListener() {
                    @Override
                    public void onUserEarnedReward(RewardItem rewardItem) {
                        grantRewardToken();
                    }
                });
            }
        });
    }

    private void grantRewardToken() {
        synchronized (REWARD_LOCK) {
            int pending = preferences.getInt(PREF_PENDING_REWARD_TOKENS, 0) + 1;
            preferences.edit().putInt(PREF_PENDING_REWARD_TOKENS, pending).apply();
        }
    }

    // Keep the existing pending count across upgrades. The head of this FIFO
    // has a stable ID until Python persists the new balance and acknowledges it.
    long getPendingRewardId() {
        synchronized (REWARD_LOCK) {
            if (preferences.getInt(PREF_PENDING_REWARD_TOKENS, 0) <= 0) {
                return 0L;
            }
            return preferences.getLong(PREF_ACKNOWLEDGED_REWARD_ID, 0L) + 1L;
        }
    }

    boolean acknowledgePendingReward(long rewardId) {
        synchronized (REWARD_LOCK) {
            long acknowledged = preferences.getLong(PREF_ACKNOWLEDGED_REWARD_ID, 0L);
            if (rewardId > 0L && rewardId <= acknowledged) {
                return true;
            }
            int pending = preferences.getInt(PREF_PENDING_REWARD_TOKENS, 0);
            if (pending <= 0 || rewardId != acknowledged + 1L) {
                return false;
            }
            return preferences.edit()
                    .putInt(PREF_PENDING_REWARD_TOKENS, pending - 1)
                    .putLong(PREF_ACKNOWLEDGED_REWARD_ID, rewardId)
                    .commit();
        }
    }

    private AdSize getAdSize() {
        DisplayMetrics metrics = activity.getResources().getDisplayMetrics();
        int adWidth = (int) (metrics.widthPixels / metrics.density);
        if (adWidth <= 0) {
            adWidth = 360;
        }
        return AdSize.getCurrentOrientationAnchoredAdaptiveBannerAdSize(
                activity,
                adWidth);
    }

    int getBannerHeightDp() {
        return bannerHeightDp;
    }

    private void clearAds() {
        hideBanner();
        rewardedAd = null;
        // Invalidate any response for the previous tab, consent or PRO state.
        rewardedGeneration++;
    }

    void onConsentChanged() {
        activity.runOnUiThread(() -> {
            clearAds();
            startMobileAdsSdk();
        });
    }

    void updateForProStatus() {
        activity.runOnUiThread(() -> {
            if (isAdRequestAllowed()) {
                startMobileAdsSdk();
            } else {
                clearAds();
            }
        });
    }

    void onResume() {
        if (!canLoadAds()) {
            clearAds();
            return;
        }
        if (bannerAdView != null) {
            bannerAdView.resume();
        }
        loadRewardedAd();
    }

    void onPause() {
        if (bannerAdView != null) {
            bannerAdView.pause();
        }
    }

    void onDestroy() {
        destroyed = true;
        clearAds();
    }
}
