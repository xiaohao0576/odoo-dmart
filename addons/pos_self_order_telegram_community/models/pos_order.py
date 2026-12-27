from odoo import fields, models


class PosOrder(models.Model):
    _inherit = "pos.order"

    telegram_community_chat_id = fields.Char(
        string="Telegram Community Chat ID",
        index="btree_not_null",
        copy=False,
        groups="point_of_sale.group_pos_user",
    )
