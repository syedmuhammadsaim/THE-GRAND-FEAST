"""Curated Phase 2 frontend showcase data (replaced by JSON repositories in Phase 5)."""

MENU_CATEGORIES: tuple[str, ...] = (
    "Pakistani & Desi Food",
    "Chinese",
    "Fast Food",
    "Pizza",
    "Burgers",
    "BBQ & Grill",
    "Biryani & Rice",
    "Pasta",
    "Seafood",
    "Sandwiches",
    "Desserts",
    "Ice Cream",
    "Juices",
    "Coffee & Tea",
    "Cold Drinks",
    "Family Platters",
    "Special Combos",
)

SHOWCASE_MENU_ITEMS: list[dict] = [
    {
        "id": "shw-01",
        "name": "Grand Royal BBQ Platter",
        "category": "BBQ & Grill",
        "description": "Seekh kebabs, chicken malai boti, tikka pieces, and garlic naan.",
        "price": 3450,
        "old_price": 3900,
        "prep_time": 25,
        "is_veg": False,
        "is_available": True,
        "allergens": "Dairy, Gluten",
        "tag": "Best Seller",
        "image": "/static/images/food-placeholder.svg",
    },
    {
        "id": "shw-02",
        "name": "Special Mutton Dum Biryani",
        "category": "Biryani & Rice",
        "description": "Fragrant aged basmati rice layered with spiced tender mutton and saffron.",
        "price": 1450,
        "old_price": None,
        "prep_time": 20,
        "is_veg": False,
        "is_available": True,
        "allergens": "Dairy",
        "tag": "Featured",
        "image": "/static/images/food-placeholder.svg",
    },
    {
        "id": "shw-03",
        "name": "Smoked Crown Crust Pizza",
        "category": "Pizza",
        "description": (
            "Wood-fired crust stuffed with cheese, chargrilled chicken, and bell peppers."
        ),
        "price": 2150,
        "old_price": 2400,
        "prep_time": 18,
        "is_veg": False,
        "is_available": True,
        "allergens": "Dairy, Gluten",
        "tag": "Popular",
        "image": "/static/images/food-placeholder.svg",
    },
    {
        "id": "shw-04",
        "name": "Szechuan Chicken & Egg Fried Rice",
        "category": "Chinese",
        "description": "Wok-tossed spicy Szechuan chicken served with classic egg fried rice.",
        "price": 1650,
        "old_price": None,
        "prep_time": 15,
        "is_veg": False,
        "is_available": True,
        "allergens": "Soy, Egg",
        "tag": "Chef Special",
        "image": "/static/images/food-placeholder.svg",
    },
    {
        "id": "shw-05",
        "name": "Peshawari Mutton Karahi",
        "category": "Pakistani & Desi Food",
        "description": (
            "Traditional tomato-base karahi slow-cooked with fresh ginger and green chilies."
        ),
        "price": 2850,
        "old_price": None,
        "prep_time": 30,
        "is_veg": False,
        "is_available": True,
        "allergens": None,
        "tag": "Signature",
        "image": "/static/images/food-placeholder.svg",
    },
    {
        "id": "shw-06",
        "name": "Classic Molten Lava Cake & Vanilla Bean",
        "category": "Desserts",
        "description": "Warm dark chocolate cake with a molten center and vanilla ice cream.",
        "price": 850,
        "old_price": None,
        "prep_time": 12,
        "is_veg": True,
        "is_available": True,
        "allergens": "Dairy, Egg, Gluten",
        "tag": "Sweet Treat",
        "image": "/static/images/food-placeholder.svg",
    },
]

SHOWCASE_DEALS: list[dict] = [
    {
        "title": "Family Feast Platter Combo",
        "deal_type": "Family Deal",
        "discount_label": "Save PKR 750",
        "description": (
            "Includes Grand BBQ Platter, 2 Mutton Biryani, 4 Naans, and 1.5L Cold Drink."
        ),
        "min_order": 4000,
        "coupon_code": "FAMILYFEAST",
    },
    {
        "title": "Midweek Burger & Fries Duo",
        "deal_type": "Weekly Deal",
        "discount_label": "15% OFF",
        "description": (
            "Two gourmet grilled burgers served with seasoned fries and two cold drinks."
        ),
        "min_order": 1800,
        "coupon_code": "MIDWEEK15",
    },
    {
        "title": "Lunch Express Biryani Bowl",
        "deal_type": "Daily Offer",
        "discount_label": "PKR 200 OFF",
        "description": (
            "Available weekdays 12:00 PM – 4:00 PM on all Biryani & Rice single servings."
        ),
        "min_order": 1000,
        "coupon_code": "LUNCH200",
    },
    {
        "title": "Coffee & Dessert Evening Pairing",
        "deal_type": "Combo Offer",
        "discount_label": "20% OFF",
        "description": "Pair any specialty espresso or karak chai with a dessert of your choice.",
        "min_order": 1200,
        "coupon_code": "CAFETREAT",
    },
]

SHOWCASE_BLOG_POSTS: list[dict] = [
    {
        "slug": "art-of-charcoal-bbq",
        "title": "The Art of Charcoal BBQ: Smoke, Spice, and Patience",
        "category": "Culinary Craft",
        "author": "THE GRAND FEAST Kitchen",
        "published_at": "2026-11-20",
        "cover_image": "/static/images/food-placeholder.svg",
        "excerpt": (
            "How temperature control and freshly ground whole spices create tender, "
            "smoky seekh kebabs and malai boti."
        ),
        "body": [
            (
                "Great barbecue begins long before the skewers meet the glowing charcoal. "
                "Freshly ground coriander, roasted cumin, and balanced marinades allow flavors "
                "to penetrate deeply without overpowering the natural richness of the cut."
            ),
            (
                "At THE GRAND FEAST, our grill masters manage live coal zones—searing on high "
                "heat to lock in juices, then finishing gently over medium embers for an "
                "unmistakable smoky aroma."
            ),
        ],
    },
    {
        "slug": "crafting-the-perfect-dum-biryani",
        "title": "Crafting Aromatic Dum Biryani with Aged Basmati",
        "category": "Heritage Recipes",
        "author": "THE GRAND FEAST Kitchen",
        "published_at": "2026-11-12",
        "cover_image": "/static/images/food-placeholder.svg",
        "excerpt": (
            "Why grain length, saffron infusion, and sealed steam cooking define an "
            "unforgettable biryani."
        ),
        "body": [
            (
                "True dum biryani is a study in layering. Parboiled aged basmati rice is gently "
                "folded over slow-braised spiced meat, topped with caramelized onions, mint, "
                "and warm saffron milk."
            ),
            (
                "Sealing the pot allows fragrant steam to rise evenly through every grain, "
                "ensuring each serving arrives fluffy, aromatic, and deeply satisfying."
            ),
        ],
    },
    {
        "slug": "multi-cuisine-dining-for-families",
        "title": "One Destination, Every Craving: Designing a Multi-Cuisine Kitchen",
        "category": "Restaurant Stories",
        "author": "THE GRAND FEAST Team",
        "published_at": "2026-11-04",
        "cover_image": "/static/images/food-placeholder.svg",
        "excerpt": (
            "How dedicated stations for Desi, Chinese, Pizza, and Cafe items keep every "
            "dish authentic."
        ),
        "body": [
            (
                "Running a multi-cuisine restaurant without diluting quality requires strict "
                "kitchen separation. Our wok station, charcoal pit, pizza oven, and pastry "
                "counter each operate with specialized chefs and dedicated equipment."
            ),
            (
                "That way, whether your table orders Peshawari Karahi alongside Crown Crust "
                "Pizza or Szechuan Noodles, every plate arrives at peak temperature and flavor."
            ),
        ],
    },
]

SHOWCASE_GALLERY: list[dict] = [
    {
        "title": "Signature BBQ Platter",
        "category": "food",
        "caption": "Fresh off the charcoal grill.",
        "image": "/static/images/food-placeholder.svg",
    },
    {
        "title": "Main Dining Hall",
        "category": "interior",
        "caption": "Warm burgundy & gold ambiance.",
        "image": "/static/images/food-placeholder.svg",
    },
    {
        "title": "Family Celebration Setup",
        "category": "events",
        "caption": "Curated seating for group feasts.",
        "image": "/static/images/food-placeholder.svg",
    },
    {
        "title": "Wood-Fired Pizza Counter",
        "category": "food",
        "caption": "Hand-stretched dough baked fresh.",
        "image": "/static/images/food-placeholder.svg",
    },
    {
        "title": "Private Dining Lounge",
        "category": "interior",
        "caption": "Comfortable space for intimate gatherings.",
        "image": "/static/images/food-placeholder.svg",
    },
    {
        "title": "Festive Dinner Evening",
        "category": "events",
        "caption": "Special occasion hosting and platters.",
        "image": "/static/images/food-placeholder.svg",
    },
]

FAQ_ITEMS: list[dict] = [
    {
        "question": "What currency are all menu prices displayed in?",
        "answer": (
            "All menu items, deals, delivery charges, and invoices at THE GRAND FEAST are "
            "displayed and calculated in Pakistani Rupees (PKR)."
        ),
    },
    {
        "question": "Do you offer Cash on Delivery and online payment options?",
        "answer": (
            "Yes. Cash on Delivery is supported alongside Manual Bank Transfer and configured "
            "online payment providers."
        ),
    },
    {
        "question": "How are discounts and coupon codes validated?",
        "answer": (
            "All promo codes, deal discounts, and order totals are strictly validated and "
            "recalculated on the server."
        ),
    },
    {
        "question": "Can I order multiple cuisines in a single order?",
        "answer": (
            "Yes! You can mix Pakistani & Desi dishes, BBQ, Chinese, Pizza, Burgers, "
            "Beverages, and Desserts in a single cart."
        ),
    },
]

LEGAL_PAGES: dict[str, dict] = {
    "privacy-policy": {
        "title": "Privacy Policy",
        "subtitle": "How THE GRAND FEAST collects, protects, and uses your information.",
        "sections": [
            {
                "title": "Information We Collect",
                "body": (
                    "We collect only the information necessary to process your orders, manage "
                    "customer accounts, and respond to inquiries—such as your name, phone "
                    "number, email, and delivery addresses."
                ),
            },
            {
                "title": "Data Security & Storage",
                "body": (
                    "Passwords are securely hashed and never stored in plaintext. Private "
                    "customer and order records are stored securely on the server and never "
                    "exposed publicly."
                ),
            },
            {
                "title": "Your Rights",
                "body": (
                    "You may update your profile, manage saved delivery addresses, or request "
                    "account deactivation through your customer account or by contacting support."
                ),
            },
        ],
    },
    "terms": {
        "title": "Terms & Conditions",
        "subtitle": "Guidelines for using THE GRAND FEAST website and ordering services.",
        "sections": [
            {
                "title": "Orders & Pricing",
                "body": (
                    "All prices are listed in PKR. Final order totals, taxes, delivery charges, "
                    "and coupon discounts are calculated and confirmed by the server at checkout."
                ),
            },
            {
                "title": "Order Confirmation",
                "body": (
                    "Orders are subject to item availability and restaurant confirmation. "
                    "Duplicate submissions are prevented automatically."
                ),
            },
            {
                "title": "Acceptable Use",
                "body": (
                    "Users agree not to misuse promotional codes, submit fraudulent orders, or "
                    "attempt unauthorized access to administrative or staff systems."
                ),
            },
        ],
    },
    "refund-policy": {
        "title": "Refund Policy",
        "subtitle": "Fair and transparent handling of order cancellations and refunds.",
        "sections": [
            {
                "title": "Order Cancellations",
                "body": (
                    "Orders may be requested for cancellation prior to kitchen preparation. Once "
                    "preparation has started, cancellations are reviewed by management."
                ),
            },
            {
                "title": "Eligible Refunds",
                "body": (
                    "Verified missing items, damaged deliveries, or cancelled prepaid orders are "
                    "eligible for refund verification and tracking by our admin team."
                ),
            },
        ],
    },
    "delivery-policy": {
        "title": "Delivery Policy",
        "subtitle": "Coverage areas, estimated preparation times, and delivery charges.",
        "sections": [
            {
                "title": "Delivery Coverage & Charges",
                "body": (
                    "Delivery charges and minimum order values depend on your selected delivery "
                    "area, as configured in our Delivery Management settings."
                ),
            },
            {
                "title": "Estimated Delivery Time",
                "body": (
                    "Most orders are freshly prepared within 15–35 minutes and dispatched "
                    "immediately via our delivery team."
                ),
            },
        ],
    },
    "help": {
        "title": "Help Centre",
        "subtitle": "Quick guidance for placing orders, tracking status, and reaching support.",
        "sections": [
            {
                "title": "Placing an Order",
                "body": (
                    "Browse the Menu, add your preferred dishes to the cart, apply any valid "
                    "coupon code, and complete checkout with your delivery details."
                ),
            },
            {
                "title": "Tracking & Support",
                "body": (
                    "Track your order status from Pending through Confirmed, Preparing, Out for "
                    "Delivery, and Delivered, or contact us via the Contact page for assistance."
                ),
            },
        ],
    },
}
