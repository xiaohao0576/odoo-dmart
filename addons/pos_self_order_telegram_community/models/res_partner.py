import re

import psycopg2

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResPartner(models.Model):
    _inherit = "res.partner"

    telegram_community_chat_id = fields.Char(
        string="Telegram Community Chat ID",
        copy=False,
        index="btree_not_null",
        groups="point_of_sale.group_pos_user",
    )

    _telegram_community_chat_id_unique = models.Constraint(
        "unique (telegram_community_chat_id)",
        "A Telegram community contact already exists for this chat ID.",
    )

    @api.model
    def _telegram_community_format_phone(self, phone):
        if not isinstance(phone, str):
            raise ValidationError(_("A telephone number is required."))
        if not re.fullmatch(r"[\d\s+]+", phone, flags=re.ASCII):
            raise ValidationError(_("The telephone number can contain only digits and spaces."))
        value = phone.strip()
        if value.startswith("+"):
            if not value.startswith("+855") or value.count("+") != 1:
                raise ValidationError(_("The telephone country code must be +855."))
            value = value[4:].strip()
        elif "+" in value:
            raise ValidationError(_("The telephone number can contain only digits and spaces."))
        digits = "".join(value.split())
        if not digits:
            raise ValidationError(_("A telephone number is required."))
        if not digits.startswith("0"):
            digits = "0" + digits
        if len(digits) > 10:
            raise ValidationError(_("The telephone number must not exceed 10 digits, including the leading 0."))
        parts = [digits[:3], digits[3:6], digits[6:]]
        return "+855 " + " ".join(part for part in parts if part)

    @api.model
    def _telegram_community_find(self, chat_id):
        partners = self.sudo().with_context(active_test=False)
        partner = partners.search(
            [("telegram_community_chat_id", "=", chat_id)], limit=1
        )
        if partner:
            return partner
        partner = partners.search([
            ("telegram_community_chat_id", "=", False),
            ("email", "=ilike", f"{chat_id}@t.me"),
            ("company_id", "in", [self.env.company.id, False]),
        ], limit=1)
        if partner:
            try:
                with self.env.cr.savepoint():
                    partner.telegram_community_chat_id = chat_id
                    partner.flush_recordset(["telegram_community_chat_id"])
            except (psycopg2.IntegrityError, ValidationError):
                partner = partners.search([("telegram_community_chat_id", "=", chat_id)], limit=1)
                if not partner:
                    raise
        return partner

    @api.model
    def _telegram_community_create(self, values):
        try:
            with self.env.cr.savepoint():
                partner = self.sudo().create(values)
                partner.flush_recordset(["telegram_community_chat_id"])
                return partner
        except (psycopg2.IntegrityError, ValidationError):
            partner = self.sudo().with_context(active_test=False).search([
                ("telegram_community_chat_id", "=", values["telegram_community_chat_id"]),
            ], limit=1)
            if not partner:
                raise
            return partner

    @api.model
    def _telegram_community_contact_values(self, config, values):
        if not isinstance(values, dict):
            raise ValidationError(_("Invalid contact information."))
        name = values.get("name")
        city = values.get("city")
        room = values.get("zip")
        street = values.get("street")
        if not isinstance(name, str) or not name.strip():
            raise ValidationError(_("A name is required."))
        if not isinstance(city, str) or not city.strip():
            raise ValidationError(_("Please select a community."))
        city = " ".join(city.split())
        allowed = {option.casefold(): option for option in config._telegram_community_names()}
        if city.casefold() not in allowed:
            raise ValidationError(_("Please select a community from the available list."))
        if not isinstance(room, str) or not room.strip():
            raise ValidationError(_("A room number is required."))
        if street is not None and not isinstance(street, str):
            raise ValidationError(_("Invalid delivery notes."))
        country = self.env.ref("base.kh", raise_if_not_found=False)
        if not country:
            raise ValidationError(_("Cambodia is not configured."))
        return {
            "name": name.strip(),
            "phone": self._telegram_community_format_phone(values.get("phone")),
            "city": allowed[city.casefold()],
            "zip": room.strip(),
            "street": (street or "").strip() or "-",
            "country_id": country.id,
            "state_id": False,
        }

    def _telegram_community_public_values(self):
        self.ensure_one()
        return {
            "name": self.name,
            "phone": self.phone,
            "email": self.email,
            "street": self.street if self.street != "-" else "",
            "city": self.city,
            "zip": self.zip,
            "country_id": self.country_id.id,
            "state_id": self.state_id.id if self.state_id else False,
        }
