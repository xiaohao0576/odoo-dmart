{
    "name": "POS Self Order Telegram Community",
    "version": "1.0",
    "category": "Sales/Point of Sale",
    "summary": "Telegram community delivery for POS self-ordering",
    "depends": ["pos_self_order", "base_address_extended"],
    "data": [
        "views/pos_config_views.xml",
        "views/telegram_index.xml",
        "views/reset.xml",
        "views/pos_order_views.xml",
    ],
    "assets": {
        "pos_self_order.assets": [
            "pos_self_order_telegram_community/static/src/**/*",
        ],
    },
    "license": "LGPL-3",
}
