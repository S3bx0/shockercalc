"""Rewarded-ad tokens and paid-module access orchestration.

The controller intentionally has no Kivy or PyJNIus imports. The application
injects the Android bridge, scheduler and the small UI callbacks it needs.
"""
from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from typing import Protocol

from tpof.mobile.entitlements import (
    FREE_PRODUCTS_PER_CATEGORY,
    MODULE_VALVES,
    REWARD_DAILY_AD_CAP,
    Entitlements,
)
from tpof.mobile.services.entitlements_ui import _sync_module_ownership

log = logging.getLogger(__name__)


class AndroidRewardedAccessActivity(Protocol):
    """Narrow native bridge contract used by the access controller."""

    def getPendingRewardId(self) -> int: ...

    def acknowledgePendingReward(self, reward_id: int) -> bool: ...

    def isRewardedAdReady(self) -> bool: ...

    def showRewardedAd(self) -> None: ...

    def isModuleValvesOwned(self) -> bool: ...

    def launchModulePurchase(self) -> None: ...


class RewardedAccessController:
    """Own rewarded tokens and access to products and the valves module."""

    PURCHASE_REFRESH_DELAYS = (1.0, 4.0, 10.0)
    REWARD_REFRESH_DELAYS = (1.0, 3.0)

    def __init__(
        self,
        *,
        is_android: bool,
        entitlements: Entitlements,
        translate: Callable[..., str],
        get_pro_no_ads: Callable[[], bool],
        get_products: Callable[[str], Sequence[str]],
        get_android_activity: Callable[[], AndroidRewardedAccessActivity],
        schedule_once: Callable[[Callable[..., None], float], object],
        refresh_valve_lock_view: Callable[[bool], None],
        show_message: Callable[[str], None],
    ) -> None:
        self._is_android = is_android
        self._entitlements = entitlements
        self._translate = translate
        self._get_pro_no_ads = get_pro_no_ads
        self._get_products = get_products
        self._get_android_activity = get_android_activity
        self._schedule_once = schedule_once
        self._refresh_valve_lock_view = refresh_valve_lock_view
        self._show_message = show_message
        self._reward_write_failed = False

    def valve_module_available(self, publish_result: Callable[[], None] | None = None) -> bool:
        """Publish an authorized valves result before spending its reward token."""
        self.refresh_module_valves_status()
        pro = self._get_pro_no_ads()
        if self._entitlements.has_module(MODULE_VALVES, pro):
            return self._publish_calculation(publish_result)
        self.credit_pending_reward_tokens()
        if self._reward_write_failed:
            return False
        if self._entitlements.reward_tokens() > 0:
            return self._publish_calculation(publish_result, spend_token=True)
        self._show_message(self._translate("valve_locked_hint"))
        return False

    def ensure_product_access(
        self,
        category: str,
        product_name: str,
        publish_result: Callable[[], None] | None = None,
    ) -> bool:
        """Publish an authorized product result before spending its reward token."""
        pro = self._get_pro_no_ads()
        if self._entitlements.is_unlocked(pro):
            return self._publish_calculation(publish_result)
        products = self._get_products(category)
        try:
            index = products.index(product_name)
        except ValueError:
            index = FREE_PRODUCTS_PER_CATEGORY
        if self._entitlements.is_product_allowed(index, pro):
            return self._publish_calculation(publish_result)
        self.credit_pending_reward_tokens()
        if self._reward_write_failed:
            return False
        if self._entitlements.reward_tokens() > 0:
            return self._publish_calculation(publish_result, spend_token=True)
        self.offer_reward_ad()
        return False

    def _publish_calculation(
        self,
        publish_result: Callable[[], None] | None,
        *,
        spend_token: bool = False,
    ) -> bool:
        # Publication and token accounting run synchronously on the Kivy UI thread.
        if publish_result is not None:
            publish_result()
        if spend_token and not self._entitlements.consume_reward_token():
            self._show_message(self._translate("reward_storage_error"))
            return False
        return True

    def refresh_module_valves_status(self) -> None:
        """Synchronize the locally cached module state with Google Play."""
        if not self._is_android:
            return
        try:
            owned = bool(self._get_android_activity().isModuleValvesOwned())
        except Exception:  # pragma: no cover - Android only
            log.debug("Nie udało się odczytać statusu modułu zaworów", exc_info=True)
            return
        _sync_module_ownership(self._entitlements, MODULE_VALVES, owned)

    def refresh_valve_lock_ui(self) -> None:
        """Refresh ownership and show or hide the module lock card."""
        self.refresh_module_valves_status()
        locked = not self._entitlements.has_module(
            MODULE_VALVES,
            self._get_pro_no_ads(),
        )
        self._refresh_valve_lock_view(locked)

    def buy_valve_module(self) -> None:
        """Launch the one-time module purchase and schedule ownership reads."""
        if self._entitlements.has_module(MODULE_VALVES, self._get_pro_no_ads()):
            return
        if not self._is_android:
            self._show_message(self._translate("pro_google_play_only"))
            return
        try:
            self._get_android_activity().launchModulePurchase()
            for delay in self.PURCHASE_REFRESH_DELAYS:
                self._schedule_once(
                    lambda *_args: self._after_valve_purchase(),
                    delay,
                )
        except Exception:  # pragma: no cover - Android only
            log.exception("Zakup modułu zaworów")
            self._show_message(self._translate("valve_purchase_unavailable"))

    def credit_pending_reward_tokens(self, *, announce: bool = False) -> int:
        """Credit each FIFO entry once, even after a crash between save and ACK."""
        self._reward_write_failed = False
        if not self._is_android:
            return 0
        granted = 0
        try:
            activity = self._get_android_activity()
            for _ in range(REWARD_DAILY_AD_CAP + 1):
                reward_id = int(activity.getPendingRewardId())
                if reward_id <= 0:
                    break
                if reward_id > self._entitlements.last_reward_id:
                    if not self._entitlements.can_watch_ad():
                        break
                    if not self._entitlements.grant_reward_for_ad(reward_id):
                        self._reward_write_failed = True
                        self._show_message(self._translate("reward_storage_error"))
                        break
                    granted += 1
                if not activity.acknowledgePendingReward(reward_id):
                    break
        except Exception:  # pragma: no cover - Android only
            log.warning("Nie udało się zsynchronizować tokenów", exc_info=True)
        if granted and announce:
            self._show_message(self._translate("ad_thanks"))
        return granted

    def offer_reward_ad(self) -> None:
        """Offer one rewarded ad in exchange for one calculation token."""
        if not self._is_android:
            self._show_message(self._translate("product_locked"))
            return
        if self.credit_pending_reward_tokens(announce=True) or self._reward_write_failed:
            return
        if not self._entitlements.can_watch_ad():
            self._show_message(self._translate("ad_limit_reached"))
            return
        try:
            activity = self._get_android_activity()
            if not bool(activity.isRewardedAdReady()):
                self._show_message(self._translate("ad_not_ready"))
                return
            activity.showRewardedAd()
            self._show_message(self._translate("watch_ad_for_token"))
            self._schedule_once(
                self._credit_pending_reward_tokens_after_delay,
                self.REWARD_REFRESH_DELAYS[0],
            )
            self._schedule_once(
                lambda *_args: self._after_reward_ad(),
                self.REWARD_REFRESH_DELAYS[1],
            )
        except Exception:  # pragma: no cover - Android only
            log.exception("Reklama rewarded")
            self._show_message(self._translate("pro_unavailable"))

    def _credit_pending_reward_tokens_after_delay(self, *_args: object) -> None:
        self.credit_pending_reward_tokens(announce=True)

    def _after_valve_purchase(self) -> None:
        was_locked = not self._entitlements.has_module(
            MODULE_VALVES,
            self._get_pro_no_ads(),
        )
        self.refresh_module_valves_status()
        self.refresh_valve_lock_ui()
        if was_locked and self._entitlements.has_module(
            MODULE_VALVES,
            self._get_pro_no_ads(),
        ):
            self._show_message(self._translate("valve_unlocked_thanks"))

    def _after_reward_ad(self) -> None:
        self.credit_pending_reward_tokens(announce=True)
        self.refresh_valve_lock_ui()
