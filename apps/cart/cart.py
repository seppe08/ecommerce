from decimal import Decimal

from django.conf import settings

from apps.catalog.models import Product

CART_SESSION_ID = getattr(settings, "CART_SESSION_ID", "cart")
COUPON_SESSION_ID = "coupon_id"


class Cart:
    """
    Session-backed shopping cart engine managing item quantities,
    line totals, discount calculations, and session persistence.
    """

    def __init__(self, request):
        self.session = request.session
        if CART_SESSION_ID not in self.session:
            self.session[CART_SESSION_ID] = {}
        self.cart = self.session[CART_SESSION_ID]
        self.coupon_id = self.session.get(COUPON_SESSION_ID)
        self._items_cache = None
        self._cached_coupon = None
        self._coupon_loaded = False

    @property
    def coupon(self):
        """
        Retrieve and validate currently applied coupon from session (cached per request).
        """
        if self._coupon_loaded:
            if self._cached_coupon is not None:
                valid, _ = self._cached_coupon.is_valid(self.get_total_price())
                if valid:
                    return self._cached_coupon
                self.remove_coupon()
            return None

        self._coupon_loaded = True
        if self.coupon_id:
            from apps.orders.models import Coupon

            try:
                coupon = Coupon.objects.get(id=self.coupon_id)
                valid, _ = coupon.is_valid(self.get_total_price())
                if valid:
                    self._cached_coupon = coupon
                    return coupon
                # Purge invalid/expired coupon
                self.remove_coupon()
            except Coupon.DoesNotExist:
                self.remove_coupon()
        return None

    def apply_coupon(self, coupon):
        """
        Store coupon id in session and update instance.
        """
        self.coupon_id = coupon.id
        self._cached_coupon = coupon
        self._coupon_loaded = True
        self.session[COUPON_SESSION_ID] = coupon.id
        self.save()

    def remove_coupon(self):
        """
        Remove coupon id from session and reset instance.
        """
        self.coupon_id = None
        self._cached_coupon = None
        self._coupon_loaded = True
        if COUPON_SESSION_ID in self.session:
            del self.session[COUPON_SESSION_ID]
            self.save()

    def get_discount(self):
        """
        Calculate discount amount based on active coupon.
        """
        coupon = self.coupon
        if coupon:
            return coupon.calculate_discount(self.get_total_price())
        return Decimal("0.00")

    def get_total_price_after_discount(self):
        """
        Calculate subtotal minus active coupon discount.
        """
        return max(Decimal("0.00"), self.get_total_price() - self.get_discount())

    def add(self, product, quantity=1, override_quantity=False):
        """
        Add a product to the cart or update its quantity.
        """
        product_id = str(product.id)
        quantity = max(1, int(quantity))

        if product_id not in self.cart:
            self.cart[product_id] = {
                "quantity": 0,
                "price": str(product.price),
            }

        if override_quantity:
            self.cart[product_id]["quantity"] = quantity
        else:
            self.cart[product_id]["quantity"] += quantity

        # Update price to current product price in case catalog updated
        self.cart[product_id]["price"] = str(product.price)
        self._items_cache = None
        self.save()

    def remove(self, product):
        """
        Remove a product from the cart. Accepts a Product instance or ID.
        """
        product_id = str(getattr(product, "id", product))
        if product_id in self.cart:
            del self.cart[product_id]
            self._items_cache = None
            self.save()

    def save(self):
        """
        Mark the session as modified so Django saves it.
        """
        try:
            self.session.modified = True
        except AttributeError:
            pass

    def _resolve_items(self):
        """
        Resolve cart session entries against active catalog products with
        live pricing, purging deleted or deactivated products.
        """
        if self._items_cache is not None:
            return self._items_cache

        if not self.cart:
            self._items_cache = []
            return self._items_cache

        product_ids = list(self.cart.keys())
        products = (
            Product.objects.filter(id__in=product_ids, is_active=True)
            .select_related("category")
            .prefetch_related("images")
        )
        product_map = {str(p.id): p for p in products}

        # Purge stale or deactivated keys
        stale_ids = [pid for pid in product_ids if pid not in product_map]
        modified = False
        if stale_ids:
            for pid in stale_ids:
                del self.cart[pid]
            modified = True

        resolved = []
        for product_id, item_data in list(self.cart.items()):
            product = product_map.get(product_id)
            if product:
                live_price = product.price
                if item_data.get("price") != str(live_price):
                    item_data["price"] = str(live_price)
                    modified = True
                item = item_data.copy()
                item["product"] = product
                item["price"] = live_price
                item["total_price"] = live_price * item["quantity"]
                resolved.append(item)

        if modified:
            self.save()

        self._items_cache = resolved
        return resolved

    def __iter__(self):
        """
        Iterate over active items in the cart with live product prices and totals.
        """
        return iter(self._resolve_items())

    def __len__(self):
        """
        Count total quantity of active items in the cart.
        """
        return sum(item["quantity"] for item in self._resolve_items())

    def get_item_count(self):
        """
        Return the total number of active items in the cart.
        """
        return sum(item["quantity"] for item in self._resolve_items())

    def get_total_price(self):
        """
        Calculate live subtotal across all active items in the cart.
        """
        return sum(
            (item["total_price"] for item in self._resolve_items()),
            Decimal("0.00"),
        )

    def clear(self):
        """
        Empty the cart and remove it from the session.
        """
        self.cart = {}
        self.coupon_id = None
        self._items_cache = None
        self._cached_coupon = None
        self._coupon_loaded = True
        if CART_SESSION_ID in self.session:
            del self.session[CART_SESSION_ID]
        if COUPON_SESSION_ID in self.session:
            del self.session[COUPON_SESSION_ID]
        self.save()
