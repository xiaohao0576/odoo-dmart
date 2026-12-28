import { _t } from "@web/core/l10n/translation";
import { ConnectionLostError, RPCError, rpc } from "@web/core/network/rpc";

export function localPhone(phone) {
    if (typeof phone !== "string") {
        return "";
    }
    return phone.trim().replace(/^\+855\s*/, "").replace(/\s+/g, "");
}

export function formatPhone(value) {
    if (typeof value !== "string") {
        return { value: "", invalid: false, tooLong: false };
    }
    let input = value.trim();
    if (input.startsWith("+855")) {
        input = input.slice(4).trim();
    }
    const invalid = /[^\d\s]/.test(input);
    let digits = input.replace(/\s+/g, "").replace(/[^\d]/g, "");
    if (digits && !digits.startsWith("0")) {
        digits = `0${digits}`;
    }
    const tooLong = digits.length > 10;
    const parts = [digits.slice(0, 3), digits.slice(3, 6), digits.slice(6)].filter(Boolean);
    return { value: parts.join(" "), invalid, tooLong };
}

export function fullPhone(value) {
    const result = formatPhone(value);
    if (!result.value || result.invalid || result.tooLong) {
        return "";
    }
    return `+855 ${result.value}`;
}

export function telegramAccessMessage() {
    return _t("Open this Mini App from Telegram to continue.");
}

export function telegramServiceUrl(username, order, chatId, amount) {
    const serviceUsername = typeof username === "string" ? username.trim().replace(/^@/, "") : "";
    if (!/^[A-Za-z0-9_]{5,32}$/.test(serviceUsername) || !chatId || !order) {
        return false;
    }
    const message = [
        "Hello, I would like to ask about my order and complete the payment.",
        `Order number: ${order.pos_reference || ""}`,
        `Order amount: ${amount}`,
        `Telegram chat ID: ${chatId}`,
    ].join("\n");
    return `https://t.me/${serviceUsername}?text=${encodeURIComponent(message)}`;
}

export async function bootstrap(service) {
    const webApp = window.Telegram?.WebApp;
    if (!webApp?.initData) {
        return { error: telegramAccessMessage() };
    }
    webApp.ready();
    try {
        const result = await rpc("/pos-self-order/telegram/bootstrap", {
            config_id: service.config.id,
            access_token: service.access_token || undefined,
            telegram_init_data: webApp.initData,
            language: service.currentLanguage?.code,
        });
        service.access_token = result.access_token;
        return result;
    } catch (error) {
        if (error instanceof RPCError) {
            return { error: error.data?.message || telegramAccessMessage() };
        }
        if (error instanceof ConnectionLostError) {
            return { error: _t("Connection lost. Please try again.") };
        }
        throw error;
    }
}

export function attachTelegramPartner(service, data) {
    if (!data) {
        return false;
    }
    const result = service.models.connectNewData({ "res.partner": [data] });
    const partner = result["res.partner"][0];
    service.telegramContact = partner;
    if (service.currentOrder && service.currentOrder.partner_id?.id !== partner.id) {
        service.currentOrder.partner_id = partner;
    }
    return partner;
}

export function isCommunityContactValid(service, partner) {
    return Boolean(
        partner &&
        partner.name &&
        fullPhone(localPhone(partner.phone)) &&
        (service.telegramCommunities || []).some((city) => city.id === Number(partner.city_id?.id ?? partner.city_id)) &&
        partner.zip?.trim() &&
        (!partner.street || partner.street === "-" || partner.street.trim())
    );
}
