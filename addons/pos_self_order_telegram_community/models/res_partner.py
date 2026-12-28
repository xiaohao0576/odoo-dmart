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
    def _telegram_community_website(self, username, phone):
        if isinstance(username, str):
            username = username.strip().removeprefix("@")
            if re.fullmatch(r"[A-Za-z0-9_]{5,32}", username):
                return f"https://t.me/{username}"
        if isinstance(phone, str):
            digits = re.sub(r"[\s().-]", "", phone)
            if digits.startswith("+855"):
                digits = digits[4:]
            elif digits.startswith("855"):
                digits = digits[3:]
            if digits.startswith("0"):
                digits = digits[1:]
            if re.fullmatch(r"[1-9][0-9]{5,8}", digits):
                return f"https://t.me/+855{digits}"
        return False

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
    def _telegram_community_contact_values(self, config, values, telegram_username=None):
        if not isinstance(values, dict):
            raise ValidationError(_("Invalid contact information."))
        name = values.get("name")
        city = config._telegram_community_city(values.get("city_id"))
        room = values.get("zip")
        street = values.get("street")
        if not isinstance(name, str) or not name.strip():
            raise ValidationError(_("A name is required."))
        if not values.get("city_id"):
            raise ValidationError(_("Please select a community."))
        if not city:
            raise ValidationError(_("Please select a community from the available list."))
        if not isinstance(room, str) or not room.strip():
            raise ValidationError(_("A room number is required."))
        if street is not None and not isinstance(street, str):
            raise ValidationError(_("Invalid delivery notes."))
        country = self.env.ref("base.kh", raise_if_not_found=False)
        if not country:
            raise ValidationError(_("Cambodia is not configured."))
        phone = self._telegram_community_format_phone(values.get("phone"))
        return {
            "name": name.strip(),
            "phone": phone,
            "website": self._telegram_community_website(telegram_username, phone),
            "city": city.name,
            "city_id": city.id,
            "zip": room.strip(),
            "street": (street or "").strip() or "-",
            "country_id": country.id,
            "state_id": city.state_id.id if city.state_id else False,
        }

    def _telegram_community_public_values(self):
        self.ensure_one()
        return {
            "name": self.name,
            "phone": self.phone,
            "email": self.email,
            "street": self.street if self.street != "-" else "",
            "city": self.city,
            "city_id": self.city_id.id if self.city_id else False,
            "zip": self.zip,
            "country_id": self.country_id.id,
            "state_id": self.state_id.id if self.state_id else False,
        }

    @api.model
    def _load_pos_self_data_fields(self, config):
        fields = super()._load_pos_self_data_fields(config)
        return [*fields, "city_id"] if "city_id" not in fields else fields

    @api.model
    def _load_pos_self_data_read(self, records, config):
        result = super()._load_pos_self_data_read(records, config)
        if records:
            cities = {partner.id: partner.city_id.id if partner.city_id else False for partner in records}
            for partner in result:
                partner["city_id"] = cities.get(partner["id"], False)
        return result
