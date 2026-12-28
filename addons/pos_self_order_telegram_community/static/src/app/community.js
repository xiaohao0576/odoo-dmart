import { patch } from "@web/core/utils/patch";
import { ConnectionLostError, RPCError, rpc } from "@web/core/network/rpc";
import { _t } from "@web/core/l10n/translation";
import { SelfOrder } from "@pos_self_order/app/services/self_order_service";
import { SelfOrderRouter } from "@pos_self_order/app/services/self_order_router_service";
import { PresetInfoPopup } from "@pos_self_order/app/components/preset_info_popup/preset_info_popup";
import { CartPage } from "@pos_self_order/app/pages/cart_page/cart_page";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";
import { attachTelegramPartner, bootstrap, formatPhone, fullPhone, isCommunityContactValid, localPhone } from "./telegram";

patch(SelfOrderRouter.prototype, {
    customLink(link) {
        if (typeof link.url === "string") {
            const path = link.url.startsWith("pos-self-order/telegram/reset/")
                ? `/${link.url}`
                : link.url;
            try {
                const url = new URL(path, window.location.href);
                if (
                    url.origin === window.location.origin &&
                    /^\/(?:[a-z]{2}(?:_[a-z]{2})?\/)?pos-self-order\/telegram\/reset\/\d+\/?$/i.test(url.pathname)
                ) {
                    if (!url.searchParams.has("access_token")) {
                        const token = new URL(window.location.href).searchParams.get("access_token");
                        if (token) {
                            url.searchParams.set("access_token", token);
                        }
                    }
                    window.location.assign(url.href);
                    return;
                }
            } catch (error) {
                if (!(error instanceof TypeError)) {
                    throw error;
                }
            }
        }
        return super.customLink(link);
    },
});

patch(SelfOrder.prototype, {
    async initMobileData() {
        if (!this.config.telegram_community_enabled) {
            return super.initMobileData();
        }
        this.ordering = false;
        this.telegramCommunities = [];
        this.telegramContact = false;
        this.telegramAccessError = false;
        const result = await bootstrap(this);
        if (result.error) {
            this.telegramAccessError = result.error;
            return;
        }
        this.telegramCommunities = result.communities || [];
        if (result.partner) {
            attachTelegramPartner(this, result.partner);
        }
        if (this.access_token && !this.isSelfSnoozed) {
            if (this.session || this.models["pos.preset"].filter((p) => p.use_timing).length > 0) {
                await this.getUserDataFromServer();
            }
            this.ordering = true;
        }
    },
    createNewOrder() {
        const order = super.createNewOrder();
        if (this.config.telegram_community_enabled) {
            const presets = this.availablePresets;
            if (presets.length === 1) {
                order.setPreset(presets[0]);
            } else if (
                this.config.default_preset_id?.service_at === "delivery" &&
                this.config.default_preset_id?.identification === "address"
            ) {
                order.setPreset(this.config.default_preset_id);
            }
            if (this.telegramContact) {
                order.partner_id = this.telegramContact;
            }
        }
        return order;
    },
    get availablePresets() {
        if (this.config.telegram_community_enabled) {
            return this.models["pos.preset"].getAll().filter(
                (preset) => preset.service_at === "delivery" && preset.identification === "address"
            );
        }
        return super.availablePresets;
    },
    isValidSelection(slot, partner) {
        if (!this.config.telegram_community_enabled) {
            return super.isValidSelection(slot, partner);
        }
        if (!this.telegramContact || !isCommunityContactValid(this, this.telegramContact)) {
            return false;
        }
        return !this.currentOrder.preset_id?.needsSlot || Boolean(slot);
    },
    async canProceedToPay() {
        if (this.config.telegram_community_enabled && this.telegramAccessError) {
            return false;
        }
        return super.canProceedToPay();
    },
    async openTelegramContact() {
        return makeAwaitable(this.dialog, PresetInfoPopup, {});
    },
});

patch(PresetInfoPopup.prototype, {
    setup() {
        super.setup();
        if (!this.selfOrder.config.telegram_community_enabled) {
            return;
        }
        const partner = this.selfOrder.telegramContact || this.selfOrder.currentOrder.partner_id;
        this.state.name = partner?.name || "";
        this.state.phoneLocal = formatPhone(localPhone(partner?.phone)).value;
        this.state.street = partner?.street === "-" ? "" : partner?.street || "";
        const partnerCityId = Number(partner?.city_id?.id ?? partner?.city_id);
        const existingCity = this.telegramCommunities.find((city) => city.id === partnerCityId);
        this.state.city = String(existingCity?.id || "");
        this.state.zip = partner?.zip || "";
        this.state.phoneError = false;
    },
    get telegramCommunityEnabled() {
        return this.selfOrder.config.telegram_community_enabled;
    },
    get telegramCommunities() {
        return this.selfOrder.telegramCommunities || [];
    },
    get telegramPhoneError() {
        if (!this.state.phoneLocal) {
            return "";
        }
        const result = formatPhone(this.state.phoneLocal);
        if (result.invalid) {
            return _t("The telephone number can contain only digits and spaces.");
        }
        if (result.tooLong) {
            return _t("The telephone number must not exceed 10 digits, including the leading 0.");
        }
        return "";
    },
    onTelegramPhoneInput(event) {
        const input = event.target;
        const value = input.value;
        const result = formatPhone(value);
        if (result.invalid) {
            this.state.phoneLocal = value;
            return;
        }
        const localValue = value.trim().replace(/^\+855\s*/, "");
        const digits = localValue.replace(/\s+/g, "");
        const addedLeadingZero = digits && !digits.startsWith("0");
        const prefixLength = localValue ? value.indexOf(localValue) : value.length;
        const digitsBeforeCursor = value.slice(prefixLength, input.selectionStart ?? value.length).replace(/\s+/g, "").length;
        const cursorDigit = Math.min(10, digitsBeforeCursor + (addedLeadingZero ? 1 : 0));
        this.state.phoneLocal = result.value;
        if (result.tooLong) {
            const capped = formatPhone(digits.slice(0, addedLeadingZero ? 9 : 10));
            this.state.phoneLocal = capped.value;
        }
        input.value = this.state.phoneLocal;
        if (input.selectionStart !== null) {
            let remaining = cursorDigit;
            let position = 0;
            while (position < input.value.length && remaining > 0) {
                if (/\d/.test(input.value[position])) {
                    remaining--;
                }
                position++;
            }
            input.setSelectionRange(position, position);
        }
    },
    get validSelection() {
        if (!this.telegramCommunityEnabled) {
            return super.validSelection;
        }
        return Boolean(
            this.state.name?.trim() &&
            fullPhone(this.state.phoneLocal) &&
            !this.telegramPhoneError &&
            this.state.city &&
            this.telegramCommunities.some((city) => String(city.id) === String(this.state.city)) &&
            this.state.zip?.trim()
        );
    },
    async setInformations() {
        if (!this.telegramCommunityEnabled) {
            return super.setInformations();
        }
        if (this.state.isSubmitting || !this.validSelection) {
            return;
        }
        this.state.isSubmitting = true;
        this.state.validationError = null;
        try {
            const result = await rpc("/pos-self-order/telegram/contact", {
                access_token: this.selfOrder.access_token,
                language: this.selfOrder.currentLanguage?.code,
                values: {
                    name: this.state.name,
                    phone: fullPhone(this.state.phoneLocal),
                    city_id: Number(this.state.city),
                    zip: this.state.zip,
                    street: this.state.street || "",
                },
            });
            const partner = attachTelegramPartner(this.selfOrder, result.partner);
            this.setPartnerAndOrderName(partner);
            this.props.getPayload({ ...this.state, email: partner.email, phone: partner.phone });
            this.props.close();
        } catch (error) {
            if (!(error instanceof RPCError || error instanceof ConnectionLostError)) {
                throw error;
            }
            this.state.validationError = {
                message: error.data?.message || _t("Could not save your contact information."),
            };
        } finally {
            this.state.isSubmitting = false;
        }
    },
});

// Keep the standard template as a fallback for non-community configurations.
PresetInfoPopup.template = "pos_self_order_telegram_community.PresetInfoPopup";

patch(CartPage.prototype, {
    get telegramCommunityEnabled() {
        return this.selfOrder.config.telegram_community_enabled;
    },
    async openTelegramContact() {
        await this.selfOrder.openTelegramContact();
    },
});
