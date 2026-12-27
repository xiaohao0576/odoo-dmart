from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PosConfig(models.Model):
    _inherit = "pos.config"

    telegram_community_enabled = fields.Boolean(string="Telegram Community Ordering")
    telegram_community_state_id = fields.Many2one(
        "res.country.state",
        string="Community State Filter",
        domain="[('country_id.code', '=', 'KH')]",
        help="Leave empty to use contacts whose state is empty. New contacts always have an empty state.",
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

    @api.constrains("telegram_community_state_id", "telegram_community_country_id")
    def _check_telegram_community_state(self):
        for config in self:
            if config.telegram_community_state_id and config.telegram_community_state_id.country_id != config.telegram_community_country_id:
                raise ValidationError(_("The community state must belong to Cambodia."))

    def _telegram_community_names(self):
        self.ensure_one()
        country = self.env.ref("base.kh", raise_if_not_found=False)
        if not country:
            return []
        domain = [
            ("country_id", "=", country.id),
            ("state_id", "=", self.telegram_community_state_id.id if self.telegram_community_state_id else False),
            ("city", "!=", False),
        ]
        records = self.env["res.partner"].sudo().with_context(active_test=False).search_read(
            domain, ["city"], order="city"
        )
        cities = {}
        for record in records:
            city = " ".join((record["city"] or "").split())
            if city:
                cities.setdefault(city.casefold(), city)
        return sorted(cities.values(), key=lambda city: (city.casefold(), city))

    @api.model
    def _load_pos_self_data_fields(self, pos_config_id):
        return [*super()._load_pos_self_data_fields(pos_config_id), "telegram_community_enabled"]
