# POS Self Order Telegram Community - Requirements

## 1. Project scope

- Module technical name: `pos_self_order_telegram_community`.
- Extend Odoo `point_of_sale` and `pos_self_order` in a custom module. Do not edit Odoo core source files.
- Target users: customers in Phnom Penh, Cambodia. The first phase supports one community; the design must support multiple communities later.
- Products include vegetables, fruit, daily necessities, and alcohol.
- Customers place orders in a Telegram Mini App. The ordering flow is delivery within the selected community.
- The restaurant module is accepted as a technical dependency and may be installed automatically; restaurant features are not enabled for this business. No tables, floors, dine-in, or restaurant-specific UI is required for this flow.
- The initial deliverable was documentation only. Implementation is now authorized and must follow this document.
- This document is the living requirements reference. Update it when requirements change.

## 2. Ordering and payment

- The first phase does not integrate online payment.
- Customers place an order, and staff contact them to arrange offline transfer or payment.
- Cashiers can record payment in the Odoo backend or normal POS interface and move the POS order from `New` to `Paid`.
- The initial phase does not require custom notifications, including Telegram, email, or SMS notifications. Do not implement a custom sender or modify `action_send_self_order_receipt()` for this phase.
- Existing standard Odoo behavior is not to be changed for notifications; this project does not guarantee a new or automatic notification in this phase.
- Delivery progress, driver assignment, dispatch, delivery completion, and live tracking are not in scope.

## 3. Telegram identity and access

- Integrate the Telegram Web App SDK and use Telegram-provided identity for customer recognition. No Odoo user login is required.
- The Odoo backend must validate Telegram `initData` and its signature using the configured Bot Token. It must not trust a raw `chat_id`, email, or other identity supplied by the browser.
- Use the verified Telegram identity to identify the customer; for private Telegram bot chats, use the verified private chat/user identity as the canonical chat ID. Do not treat `chat_instance` as a customer ID.
- Reject unauthenticated or invalid Telegram identity on customer data and order-submission routes. The Mini App is only for use inside Telegram; opening the URL in an ordinary browser without a valid Telegram identity must not allow ordering.
- Public product browsing is not a requirement; customer data and order submission must not be accessible without valid Telegram identity.
- Reuse the same Odoo contact for the same verified Telegram identity. Do not create a duplicate contact for subsequent orders or contact edits.
- Store the verified Telegram ID in a dedicated contact field with an appropriate uniqueness constraint; the synthetic email is not a substitute for this identity.
- For compatibility, a backend contact with the exact synthetic email derived from the verified ID and an empty dedicated ID may be adopted; a browser-supplied email is never used for identification.
- The Bot Token is needed for backend verification, even though outgoing Telegram notifications are out of scope. Provide a system configuration example for the operator, without committing a real token. Keep the token out of the frontend, logs, and Git.

## 4. Contact creation and updates

The POS preset is configured with `identification = 'address'`. The first order collects the following information:

| Field | Behavior |
| --- | --- |
| `name` | Customer supplies their name. Keep the field's original meaning. |
| `phone` | Required. The country calling code is fixed to Cambodia `+855`, displayed read-only; customers cannot select or edit it. The local number is formatted and validated as specified below. |
| `email` | Automatically populate `<telegram_chat_id>@t.me`, for example `741120800@t.me`. Do not show this field and do not let customers edit it. |
| `country_id` | Automatically set to Cambodia (`base.kh`). Do not show it and do not let customers set it. |
| `state_id` | Default empty. Do not show it and do not let customers set it. |
| `city` | Show a selectable community list. Store the selected community name in `res.partner.city`; do not rename the backend field. |
| `zip` | Show as "Room number" in the self-order frontend only. This is a required field. Keep `zip` and its standard backend label unchanged. |
| `street` | Repurpose as optional delivery notes, for example "Do not knock" or "Leave at the door". If empty, submit `-` to satisfy the base self-order address check. |

- On a subsequent visit, a verified Telegram identity must load the existing contact and its information; the customer must not need to enter it again.
- Allow the customer to edit their contact information. Save changes to the same `res.partner` record, never create a replacement.
- If a customer moves to a different community, update the current community (`city`) and room (`zip`) on the existing contact. Do not add a separate history of previous community/room values to this project.
- For a new contact, `state_id` remains empty by default. Do not infer or write a state from a selected community unless explicitly required by a future change.
- The form must not require a Google Places API Key and must work without address autocomplete.
- Do not present a separate `street2` input in this phase.

### Phone input rules

- The phone field is mandatory; an empty phone cannot be submitted.
- The country calling code `+855` is fixed and read-only. Do not show a country selector or allow the customer to replace the code.
- The local number is entered separately from `+855`. The maximum is 10 digits **including** the leading `0`; the country code is not counted.
- Before formatting, normalize pasted or typed spacing. If the local digits do not start with `0`, automatically prepend `0` in the frontend. Do not add another `0` if it already starts with one.
- Separate the local digits into groups of three with spaces for readability: use `3-3-3` for 9 digits and `3-3-4` for 10 digits. For shorter input, use groups of three with any remaining digits in the last group.
- Example: `12345678` becomes `012 345 678`.
- Example: `123456789` or `0123456789` becomes `012 345 6789`; the last group contains four digits for a 10-digit local number.
- The displayed grouping spaces may be written to `res.partner.phone` in the backend. The full saved value can therefore be `+855 012 345 678`; the country code is separate from the formatted local number.
- Reject more than 10 local digits after normalization and leading-zero handling. The frontend must not accept further digits once 10 are present: keep the first 10 and do not show extra digits in the input. The backend must still reject oversized values supplied directly.
- Prevent invalid characters from being accepted as part of the number; spacing is allowed for readability. The minimum local digit count is not specified in this phase and must not be silently assumed.

## 5. Community list from `res.partner.city`

- The source of selectable communities is the `city` values already configured on backend `res.partner` records. Do not introduce a separate community master table or require a separate community configuration.
- The frontend uses `city`, not `city_id`. `city_id` is not the selection source, and it must not be implicitly populated as a new requirement.
- Read distinct, non-empty `city` names; normalize whitespace for deduplication and display them in a stable order.
- Filter the source records by country and state: country is Cambodia; the state filter must match the effective state context. The default effective `state_id` is empty, so the default list only includes records with empty `state_id`; do not silently include records with a different state.
- If backend records have a non-empty `state_id` and the default filter is empty, those records do not qualify. The backend data must be aligned with the chosen filter; do not silently broaden the filter or populate a state on new contacts.
- Only expose community names to the public frontend, not customer records, contact IDs, emails, phone numbers, or other personal data.
- The frontend displays the community name as a selection, and writes that name to `res.partner.city` on creation or update.
- The backend label remains `City`. Only the self-order frontend label changes to "Community".

## 6. Language and frontend

- Support Chinese, English, and Khmer for the added interface labels and messages.
- The `zip` field must display "Room number" in English, with corresponding Chinese and Khmer translations.
- The `city` field must display "Community" in English, with corresponding Chinese and Khmer translations.
- Translate the repurposed `street` label, for example "Delivery notes", and the project-specific validation and Telegram access messages.
- Keep existing standard frontend translations where available; add project-specific translations without changing global field labels.
- The address experience must work without Google Places, tables, or restaurant-specific steps.

## 7. Technical and security requirements

- Keep all extensions in `pos_self_order_telegram_community`; do not edit standard Odoo files.
- Use custom module extensions to adapt the base `pos_self_order` flow for a non-restaurant business, while accepting `pos_restaurant` as an installed technical dependency.
- Keep Telegram credentials on the server side. Do not expose a Bot Token to the frontend or put a real token in Git.
- Plan a safe configuration example, such as `.env.example`, when implementation starts. Do not include real secrets in it.
- Validate Telegram data and enforce access on the backend, not only in the frontend.
- Keep Telegram identity, email generation, and contact reuse separate from generic email/SMTP handling. No custom outbound notification channel is to be developed in this phase.
- The scope does not require online payment, Google Places, restaurant operations, delivery tracking, or custom notifications.

## 8. Acceptance criteria

1. The module is installed as a custom extension without modifying Odoo core files.
2. Opening the Mini App without a valid Telegram identity cannot submit an order or access a customer's contact data.
3. The first valid Telegram identity can create one contact and place an order.
4. The same verified Telegram identity reuses the existing contact and does not create a duplicate, including after contact edits.
5. The customer cannot enter or modify the synthetic email; it matches their verified Telegram ID.
6. New contacts get Cambodia as country and empty state by default. Neither field is exposed to the customer.
7. The phone field is mandatory and has a fixed, read-only `+855` country code. The local number receives a leading `0` when absent, is grouped `3-3-3` for 9 digits or `3-3-4` for 10 digits, and cannot exceed 10 digits including that `0`; grouping spaces may be saved in the backend.
8. The community selector displays distinct names from backend contacts matching the Cambodia and effective state filters. It does not expose personal data.
9. The room number is required, while delivery notes are optional. Empty notes submit `-` to the standard backend check.
10. Changing a community or room updates the existing contact and does not add previous-address history.
11. The standard backend labels for `city` and `zip` remain unchanged; the frontend labels are translated in Chinese, English, and Khmer.
12. The flow works without Google Places and without configured tables or restaurant operations.
13. Staff can continue to record offline payment through the normal POS/backend workflow.
14. No custom Telegram, email, or SMS notification implementation is introduced in this phase.

## 9. Confirmed decisions and remaining clarification

- Confirmed: restaurant module dependency is acceptable; restaurant business features are not enabled.
- Confirmed: room number is required.
- Confirmed: phone is required; `+855` is fixed and read-only; prepend `0` if missing, group as `3-3-3` for 9 digits or `3-3-4` for 10 digits, and limit local digits to 10 including the leading `0`.
- Confirmed: Chinese, English, and Khmer are required.
- Confirmed: no custom notifications in this phase.
- Confirmed: moving between communities updates the current contact; previous information need not be preserved.
- Confirmed: module name is `pos_self_order_telegram_community`.
- Confirmed: community choices come from backend `res.partner.city` values; `city_id` is not the selection source.
- Confirmed: ordering without valid Telegram identity is prohibited.
- No minimum local phone digit count has been specified; only the maximum of 10 digits is enforced in this phase.

## 10. Deployment configuration

- Enable `Telegram Community Ordering` on the target POS configuration. Leave its restaurant business setting disabled and configure a delivery preset with `identification = address`; enabling the feature turns on POS presets by default.
- Set the `pos_self_order_telegram_community.bot_token` Odoo system parameter to the real Telegram Bot Token, or copy `.env.example` to `.env` in this module and set `TELEGRAM_BOT_TOKEN`. The process environment variable of the same name also works and takes precedence. Do not commit the real token.
- Configure backend contacts with Cambodia as country, the intended state filter, and the community name in `city`. The default state filter is empty; in that case contacts with a non-empty state are not selectable.
- Enable Chinese (`zh_CN`), English, and Khmer (`km`) in Odoo and make them available in the self-order configuration as needed.
- Use the Mini App's normal POS self-order URL with the target POS configuration; Telegram must supply valid `initData`.
