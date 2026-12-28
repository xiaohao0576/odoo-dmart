import hashlib
import hmac
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import parse_qsl

from werkzeug.exceptions import Forbidden, NotFound, Unauthorized

from odoo import _, http
from odoo.addons.pos_self_order.controllers.orders import PosSelfOrderController
from odoo.exceptions import UserError, ValidationError
from odoo.http import request
from odoo.tools import consteq


_SESSION_KEY = "pos_self_order_telegram_community_identity"
_TOKEN_PARAMETER = "pos_self_order_telegram_community.bot_token"
_MAX_INIT_DATA_AGE = 86400


class TelegramCommunityController(PosSelfOrderController):
    @http.route("/pos-self-order/telegram/reset/<int:config_id>", auth="public", type="http", website=True)
    def telegram_reset(self, config_id, access_token=None):
        config = self._telegram_config(config_id=config_id)
        if access_token and not consteq(config.access_token or "", access_token):
            raise NotFound()
        target = config._get_self_order_route()
        language = request.cookies.get("frontend_lang")
        if language:
            lang = request.env["res.lang"].sudo()._lang_get(language)
            if lang and lang.url_code:
                target = f"/{lang.url_code}{target}"
        return request.render("pos_self_order_telegram_community.reset", {
            "target_url": target,
            "database_name": f"pos-self-order-{config.access_token}",
        })

    def _telegram_config(self, access_token=None, config_id=None, language=None):
        domain = [("telegram_community_enabled", "=", True)]
        if access_token:
            domain.append(("access_token", "=", access_token))
        elif config_id:
            if isinstance(config_id, bool) or not str(config_id).isdigit():
                raise NotFound()
            domain.append(("id", "=", int(config_id)))
        else:
            raise Unauthorized()
        config = request.env["pos.config"].sudo().search(domain, limit=1)
        if not config:
            raise NotFound()
        company = config.company_id
        user = config.self_ordering_default_user_id
        if not user:
            raise Forbidden(_("The self-order default user is not configured."))
        available = {lang.code for lang in config.self_ordering_available_language_ids}
        requested = [language, request.cookies.get("frontend_lang"), config.self_ordering_default_language_id.code]
        lang = next((
            code for code in requested
            if isinstance(code, str) and code in available
            and request.env["res.lang"].sudo()._get_code(code)
        ), request.env.lang)
        return config.sudo(False).with_company(company).with_user(user).with_context(
            allowed_company_ids=company.ids,
            lang=lang,
        )

    def _telegram_identity(self, config):
        if not config.telegram_community_enabled:
            return False
        identity = self._telegram_session_identity(config)
        if not identity or identity.get("expires", 0) <= int(time.time()) or not identity.get("chat_id"):
            raise Unauthorized(_("Open this Mini App from Telegram to continue."))
        return identity["chat_id"]

    def _telegram_session_identity(self, config):
        sessions = request.session.get(_SESSION_KEY, {})
        return sessions.get(str(config.id), {}) if isinstance(sessions, dict) else {}

    def _telegram_token(self):
        if token := os.environ.get("TELEGRAM_BOT_TOKEN"):
            return token
        env_file = Path(__file__).resolve().parent.parent / ".env"
        if env_file.is_file():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                key, separator, value = line.strip().removeprefix("export ").partition("=")
                if separator and key.strip() == "TELEGRAM_BOT_TOKEN":
                    value = value.strip()
                    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                        value = value[1:-1]
                    if value:
                        return value
        return request.env["ir.config_parameter"].sudo().get_str(_TOKEN_PARAMETER)

    def _telegram_verify(self, init_data):
        if not isinstance(init_data, str) or not init_data or len(init_data) > 8192:
            raise Unauthorized(_("A valid Telegram identity is required."))
        token = self._telegram_token()
        if not token:
            raise Forbidden(_("Telegram ordering is not configured."))
        try:
            pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True, encoding="utf-8", errors="strict")
            data = {}
            for key, value in pairs:
                if key in data:
                    raise ValueError
                data[key] = value
            received_hash = data.pop("hash", "")
            if not re.fullmatch(r"[0-9a-fA-F]{64}", received_hash):
                raise ValueError
            data_check = "\n".join(f"{key}={value}" for key, value in sorted(data.items()))
            secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
            expected = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
            if not consteq(expected, received_hash.lower()):
                raise ValueError
            auth_date = int(data.get("auth_date", "0"))
            now = int(time.time())
            if not 0 < auth_date <= now + 30 or now - auth_date > _MAX_INIT_DATA_AGE:
                raise ValueError
            user = json.loads(data.get("user", "{}"))
            if not isinstance(user, dict) or isinstance(user.get("id"), bool) or not isinstance(user.get("id"), int) or user["id"] <= 0:
                raise ValueError
            if data.get("chat_type") and data["chat_type"] not in ("private", "sender"):
                raise ValueError
            if data.get("chat"):
                chat = json.loads(data["chat"])
                if not isinstance(chat, dict) or chat.get("type") != "private" or chat.get("id") != user["id"]:
                    raise ValueError
            username = user.get("username")
            return str(user["id"]), min(now + _MAX_INIT_DATA_AGE, auth_date + _MAX_INIT_DATA_AGE), username if isinstance(username, str) else False
        except (ValueError, TypeError, UnicodeError):
            raise Unauthorized(_("A valid Telegram identity is required.")) from None

    def _telegram_partner(self, config, chat_id):
        return config.env["res.partner"]._telegram_community_find(chat_id)

    def _telegram_partner_response(self, config, partner):
        if not partner:
            return False
        return {
            "id": config.env["pos.order"]._get_signed_self_partner_id(config, partner.id),
            **partner._telegram_community_public_values(),
        }

    def _telegram_open_order(self, config, chat_id):
        return config.env["pos.order"].sudo().search([
            ("config_id", "=", config.id),
            ("telegram_community_chat_id", "=", chat_id),
            ("state", "=", "draft"),
        ], limit=1)

    def _telegram_check_order(self, config, order, chat_id):
        if not isinstance(order, dict):
            raise Forbidden()
        if order.get("id") and isinstance(order["id"], int):
            existing = config.env["pos.order"].sudo().browse(order["id"])
            if not existing.exists() or existing.config_id != config or not consteq(existing.telegram_community_chat_id or "", chat_id):
                raise Forbidden()
        if order.get("uuid"):
            existing = config.env["pos.order"].sudo().search([("uuid", "=", order["uuid"])], limit=1)
            if existing and (existing.config_id != config or not consteq(existing.telegram_community_chat_id or "", chat_id)):
                raise Forbidden()
        if order.get("preset_id"):
            preset = config.env["pos.preset"].browse(order["preset_id"])
            if (
                not preset.exists()
                or preset.service_at != "delivery"
                or preset.identification != "address"
                or preset not in config.available_preset_ids | config.default_preset_id
            ):
                raise Forbidden(_("Please select a delivery preset."))

    @http.route("/pos-self-order/telegram/bootstrap", auth="public", type="jsonrpc", website=True)
    def telegram_bootstrap(self, config_id, access_token=None, telegram_init_data=None, language=None):
        config = self._telegram_config(access_token, config_id, language=language)
        chat_id, expires, username = self._telegram_verify(telegram_init_data)
        identities = request.session.get(_SESSION_KEY, {})
        identities = dict(identities) if isinstance(identities, dict) else {}
        identities[str(config.id)] = {"chat_id": chat_id, "expires": expires, "username": username}
        request.session[_SESSION_KEY] = identities
        partner = self._telegram_partner(config, chat_id)
        open_order = self._telegram_open_order(config, chat_id)
        return {
            "access_token": config.access_token,
            "chat_id": chat_id,
            "communities": config._telegram_community_options(),
            "partner": self._telegram_partner_response(config, partner),
            "orders": self._generate_return_values(open_order, config) if open_order else {},
        }

    @http.route("/pos-self-order/telegram/contact", auth="public", type="jsonrpc", website=True)
    def telegram_contact(self, access_token, values=None, language=None):
        config = self._telegram_config(access_token, language=language)
        chat_id = self._telegram_identity(config)
        partner_model = config.env["res.partner"]
        partner = self._telegram_partner(config, chat_id)
        username = self._telegram_session_identity(config).get("username")
        data = partner_model._telegram_community_contact_values(config, values, telegram_username=username)
        if partner:
            data = {
                **data,
                "email": f"{chat_id}@t.me",
            }
            partner.write(data)
        else:
            data = {
                **data,
                "email": f"{chat_id}@t.me",
                "telegram_community_chat_id": chat_id,
                "company_id": config.company_id.id,
            }
            partner = partner_model._telegram_community_create(data)
            if partner.name != data["name"] or partner.phone != data["phone"] or partner.city_id.id != data["city_id"] or partner.city != data["city"] or partner.zip != data["zip"] or partner.street != data["street"] or (partner.state_id.id if partner.state_id else False) != data["state_id"] or (partner.website or False) != data["website"]:
                partner.write(data)
        return {"partner": self._telegram_partner_response(config, partner)}

    @http.route()
    def validate_partner(self, access_token, name=None, phone=None, street=None, zip=None, city=None, country_id=None, state_id=None, partner_id=None, email=None, preset_id=None, city_id=None):
        config = super()._verify_pos_config(access_token)
        if not config.telegram_community_enabled:
            return super().validate_partner(access_token, name, phone, street, zip, city, country_id, state_id, partner_id, email, preset_id)
        chat_id = self._telegram_identity(config)
        partner = self._telegram_partner(config, chat_id)
        if partner and not any([name, phone, street, zip, city, city_id]) and partner.city_id:
            return {"res.partner": [{"id": config.env["pos.order"]._get_signed_self_partner_id(config, partner.id)}]}
        if not any([name, phone, street, zip, city, city_id]):
            raise Forbidden(_("Please complete your contact information."))
        result = self.telegram_contact(access_token, {
            "name": name, "phone": phone, "street": street, "zip": zip, "city_id": city_id or city,
        })
        return {"res.partner": [result["partner"]]}

    @http.route()
    def process_order(self, order, access_token, table_identifier, device_type):
        config = super()._verify_pos_config(access_token)
        if not config.telegram_community_enabled:
            return super().process_order(order, access_token, table_identifier, device_type)
        chat_id = self._telegram_identity(config)
        if device_type != "mobile":
            raise Forbidden()
        self._telegram_check_order(config, order, chat_id)
        partner = self._telegram_partner(config, chat_id)
        if not partner or not partner.phone or not partner.city_id or not (partner.zip or "").strip():
            raise Forbidden(_("Please complete your contact information before ordering."))
        config.env["res.partner"]._telegram_community_format_phone(partner.phone)
        city = config._telegram_community_city(partner.city_id.id)
        if not city:
            raise Forbidden(_("Please select a community from the available list."))
        if not order.get("preset_id"):
            raise Forbidden(_("Please select a delivery preset."))
        # Serialize new submissions for this contact, including different browser tabs.
        config.env.cr.execute("SELECT id FROM res_partner WHERE id = %s FOR UPDATE", [partner.id])
        open_order = self._telegram_open_order(config, chat_id)
        if open_order and open_order.uuid != order.get("uuid") and str(open_order.id) != str(order.get("id")):
            raise UserError(_("You already have an unpaid order. Please complete or cancel it before placing a new order."))
        order = {
            **order,
            "partner_id": config.env["pos.order"]._get_signed_self_partner_id(config, partner.id),
            "email": partner.email,
            "mobile": partner.phone,
        }
        result = super().process_order(order, access_token, None, device_type)
        for data in result.get("pos.order", []):
            if data.get("id"):
                saved = config.env["pos.order"].sudo().browse(data["id"])
                if saved.exists() and saved.config_id == config and saved.partner_id == partner:
                    saved.telegram_community_chat_id = chat_id
        return result

    @http.route()
    def get_orders_by_access_token(self, access_token, order_access_tokens, table_identifier=None):
        config = super()._verify_pos_config(access_token)
        if not config.telegram_community_enabled:
            return super().get_orders_by_access_token(access_token, order_access_tokens, table_identifier)
        chat_id = self._telegram_identity(config)
        if not isinstance(order_access_tokens, list):
            raise Forbidden()
        tokens = {item.get("access_token") for item in order_access_tokens if isinstance(item, dict) and isinstance(item.get("access_token"), str)}
        orders = config.env["pos.order"].sudo().search([
            ("access_token", "in", list(tokens)),
            ("telegram_community_chat_id", "=", chat_id),
            ("config_id", "=", config.id),
        ])
        open_order = self._telegram_open_order(config, chat_id)
        if open_order:
            orders = orders.filtered(lambda order: order.state != "draft" or order == open_order) | open_order
        return self._generate_return_values(orders, config) if orders else {}

    @http.route()
    def get_order(self, access_token, order_id, order_access_token):
        config = super()._verify_pos_config(access_token)
        if config.telegram_community_enabled:
            chat_id = self._telegram_identity(config)
            order = config.env["pos.order"].sudo().browse(order_id)
            if not order.exists() or order.config_id != config or not consteq(order.telegram_community_chat_id or "", chat_id):
                raise NotFound()
        return super().get_order(access_token, order_id, order_access_token)

    @http.route()
    def remove_order(self, access_token, order_id, order_access_token):
        config = super()._verify_pos_config(access_token)
        if config.telegram_community_enabled:
            chat_id = self._telegram_identity(config)
            order = config.env["pos.order"].sudo().browse(order_id)
            if not order.exists() or order.config_id != config or not consteq(order.telegram_community_chat_id or "", chat_id):
                raise NotFound()
        return super().remove_order(access_token, order_id, order_access_token)

    @http.route()
    def pos_self_order_receipt(self, order_id, access_token=None):
        order = request.env["pos.order"].sudo().browse(order_id)
        if order.exists() and order.config_id.telegram_community_enabled:
            chat_id = self._telegram_identity(order.config_id)
            if not consteq(order.telegram_community_chat_id or "", chat_id):
                raise NotFound()
        return super().pos_self_order_receipt(order_id, access_token)
