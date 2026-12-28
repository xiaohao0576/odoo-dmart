import re
from urllib.parse import urlsplit

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class PosOrder(models.Model):
    _inherit = "pos.order"

    telegram_community_chat_id = fields.Char(
        string="Telegram Community Chat ID",
        index="btree_not_null",
        copy=False,
        groups="point_of_sale.group_pos_user",
    )
    telegram_community_customer_url = fields.Char(
        string="Telegram Customer URL",
        compute="_compute_telegram_community_customer_url",
    )

    @api.depends("partner_id", "partner_id.website", "partner_id.phone", "telegram_community_chat_id")
    def _compute_telegram_community_customer_url(self):
        for order in self:
            partner = order.partner_id
            if not partner and order.telegram_community_chat_id:
                partner = order.env["res.partner"].sudo()._telegram_community_find(order.telegram_community_chat_id)
            website = partner.website or ""
            try:
                url = urlsplit(website)
            except ValueError:
                url = None
            if (
                not url
                or url.scheme not in ("http", "https")
                or url.netloc.lower() != "t.me"
                or url.query
                or url.fragment
                or not re.fullmatch(r"/(?:[A-Za-z0-9_]{5,32}|\+[1-9][0-9]{6,14})/?", url.path)
            ):
                order.telegram_community_customer_url = (
                    partner._telegram_community_website(False, partner.phone) if partner else False
                )
                continue
            order.telegram_community_customer_url = f"https://t.me{url.path}"

    def action_open_telegram_customer(self):
        self.ensure_one()
        if not self.telegram_community_customer_url:
            raise UserError(_("No Telegram contact link is available for this customer."))
        return {
            "type": "ir.actions.act_url",
            "url": self.telegram_community_customer_url,
            "target": "new",
        }
