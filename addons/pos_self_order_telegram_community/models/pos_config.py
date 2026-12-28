import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PosConfig(models.Model):
    _inherit = "pos.config"

    telegram_community_enabled = fields.Boolean(string="Telegram Community Ordering")
    telegram_community_service_username = fields.Char(
        string="Telegram Customer Service Username",
        help="Telegram username for customer service, with or without @.",
    )
    telegram_community_state_id = fields.Many2one(
        "res.country.state",
        string="Community State Filter",
        domain="[('country_id.code', '=', 'KH')]",
        help="Deprecated: community choices are now loaded from res.city without a state filter.",
    )
    telegram_community_country_id = fields.Many2one(
        "res.country",
        string="Community Country",
        default=lambda self: self.env.ref("base.kh", raise_if_not_found=False),
        readonly=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("telegram_community_enabled"):
                country = self.env.ref("base.kh", raise_if_not_found=False)
                vals.update({
                    "self_ordering_mode": "mobile",
                    "telegram_community_country_id": country.id if country else False,
                })
                vals.setdefault("use_presets", True)
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("telegram_community_enabled"):
            country = self.env.ref("base.kh", raise_if_not_found=False)
            vals = {
                **vals,
                "self_ordering_mode": "mobile",
                "telegram_community_country_id": country.id if country else False,
            }
            vals.setdefault("use_presets", True)
        return super().write(vals)

    @api.depends("module_pos_restaurant", "telegram_community_enabled")
    def _compute_self_order(self):
        standard = self.filtered(lambda config: not config.telegram_community_enabled)
        if standard:
            super(PosConfig, standard)._compute_self_order()
        for config in self - standard:
            if config.self_ordering_mode == "nothing":
                config.self_ordering_mode = "mobile"

    @api.constrains("telegram_community_enabled", "module_pos_restaurant")
    def _check_telegram_community_restaurant(self):
        if any(config.telegram_community_enabled and config.module_pos_restaurant for config in self):
            raise ValidationError(_("Telegram community ordering cannot be enabled for a restaurant POS."))

    @api.constrains("telegram_community_service_username")
    def _check_telegram_community_service_username(self):
        for config in self:
            value = (config.telegram_community_service_username or "").strip()
            username = value.removeprefix("@")
            if value and not re.fullmatch(r"[A-Za-z0-9_]{5,32}", username):
                raise ValidationError(_("Enter a valid Telegram username (5 to 32 letters, digits or underscores)."))

    def _telegram_community_options(self):
        self.ensure_one()
        country = self.env.ref("base.kh", raise_if_not_found=False)
        if not country:
            return []
        return self.env["res.city"].sudo().search_read(
            [("country_id", "=", country.id)], ["id", "name"], order="id"
        )

    def _telegram_community_city(self, city_id):
        self.ensure_one()
        if isinstance(city_id, bool):
            return self.env["res.city"]
        if isinstance(city_id, str) and city_id.isdigit():
            city_id = int(city_id)
        if not isinstance(city_id, int) or city_id <= 0:
            return self.env["res.city"]
        country = self.env.ref("base.kh", raise_if_not_found=False)
        if not country:
            return self.env["res.city"]
        return self.env["res.city"].sudo().search([
            ("id", "=", city_id), ("country_id", "=", country.id),
        ], limit=1)

    @api.model
    def _load_pos_self_data_fields(self, pos_config_id):
        return [
            *super()._load_pos_self_data_fields(pos_config_id),
            "telegram_community_enabled",
            "telegram_community_service_username",
        ]
