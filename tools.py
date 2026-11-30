"""Tool bridge: 10 plain Python functions that call the e-commerce FastAPI backend.

Every function has Type Hints and a precise Docstring because the Gemini SDK
builds the function-calling schema automatically from them.

Every tool returns a JSON-serialisable dict. On failure the dict contains an
"error" key (never an exception), so the model can read it and react.
"""

import os
from typing import Any, Dict, List
from urllib.parse import quote

import requests
from dotenv import load_dotenv

load_dotenv()

BACKEND_URL: str = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
REQUEST_TIMEOUT: float = float(os.getenv("BACKEND_TIMEOUT", "15"))


# ---------------------------------------------------------------------------
# Internal HTTP helper
# ---------------------------------------------------------------------------
def _call(method: str, path: str, **kwargs: Any) -> Dict[str, Any]:
    """Send one HTTP request to the backend and normalise the result.

    Returns the parsed JSON body (wrapped in {"items": [...]} when it is a
    list) or {"error": <message>, "status_code": <int>} on any failure.
    """
    url = f"{BACKEND_URL}{path}"
    try:
        response = requests.request(method, url, timeout=REQUEST_TIMEOUT, **kwargs)
    except requests.exceptions.RequestException as exc:
        return {"error": f"Backend is unreachable: {exc.__class__.__name__}", "status_code": 0}

    try:
        body = response.json()
    except ValueError:
        body = None

    if response.status_code >= 400:
        detail = body.get("detail") if isinstance(body, dict) else None
        return {"error": detail or f"Backend returned HTTP {response.status_code}",
                "status_code": response.status_code}

    if isinstance(body, list):
        return {"count": len(body), "items": body}
    return body if isinstance(body, dict) else {"result": body}


# ---------------------------------------------------------------------------
# Tool 01 - list_categories
# ---------------------------------------------------------------------------
def list_categories() -> Dict[str, Any]:
    """List all store categories (sections) that currently exist.

    Use this when the customer asks what the store sells or wants to browse
    by section. Takes no parameters.

    Returns:
        A dict with "count" and "items", where each item has id, name, description.
    """
    return _call("GET", "/categories")


# ---------------------------------------------------------------------------
# Tool 02 - search_products
# ---------------------------------------------------------------------------
def search_products(keyword: str = "", category_id: int = 0, in_stock_only: bool = False) -> Dict[str, Any]:
    """Search products by name keyword and/or category, optionally only in-stock ones.

    Product names in the store are in English, so pass English keywords
    (for example "keyboard", "gaming mouse", "headphones"). Multi-word
    keywords match when every word appears in the product name or description.

    Args:
        keyword: Words to look for in the product name. Empty string means no name filter.
        category_id: Category id to restrict the search to. 0 means all categories.
        in_stock_only: When True, return only products with stock greater than zero.

    Returns:
        A dict with "count" and "items"; each item has id, name, description,
        price, stock, category_id. An empty "items" list means nothing matched.
    """
    keyword = (keyword or "").strip()
    params: Dict[str, Any] = {"limit": 100}
    if category_id:
        params["category_id"] = category_id
    if in_stock_only:
        params["in_stock_only"] = "true"
    if keyword:
        params["search"] = keyword

    result = _call("GET", "/products", params=params)
    if "error" in result or result.get("items") or " " not in keyword:
        return result

    # Fallback for multi-word keywords: backend only matches the exact phrase in the
    # name, so retry by requiring every word to appear in the name or description.
    params.pop("search")
    broad = _call("GET", "/products", params=params)
    if "error" in broad:
        return broad
    words: List[str] = [w.lower() for w in keyword.split() if w]
    matches = [
        p for p in broad.get("items", [])
        if all(w in f"{p['name']} {p.get('description') or ''}".lower() for w in words)
    ]
    return {"count": len(matches), "items": matches}


# ---------------------------------------------------------------------------
# Tool 03 - get_product_details
# ---------------------------------------------------------------------------
def get_product_details(product_id: int) -> Dict[str, Any]:
    """Get full details (description, price, remaining stock) of one product.

    Args:
        product_id: The numeric product id, taken from a previous search result.

    Returns:
        A dict with id, name, description, price, stock, category_id,
        or an "error" key if the product does not exist.
    """
    return _call("GET", f"/products/{int(product_id)}")


# ---------------------------------------------------------------------------
# Tool 04 - get_customer_cart
# ---------------------------------------------------------------------------
def get_customer_cart(customer_name: str) -> Dict[str, Any]:
    """Show the items in a customer's shopping cart and the financial total.

    Args:
        customer_name: The customer's WhatsApp ID (phone number) used as the cart owner.

    Returns:
        A dict with "items" (each with id, product_id, product_name, unit_price,
        quantity, subtotal), "total_items" and "total_price". An empty cart has
        an empty "items" list and total_price 0.
    """
    return _call("GET", f"/cart/{quote(customer_name, safe='')}")


# ---------------------------------------------------------------------------
# Tool 05 - add_item_to_cart
# ---------------------------------------------------------------------------
def add_item_to_cart(customer_name: str, product_id: int, quantity: int = 1) -> Dict[str, Any]:
    """Add a quantity of a product to the customer's cart (stock is verified).

    Args:
        customer_name: The customer's WhatsApp ID (phone number) used as the cart owner.
        product_id: The numeric product id to add.
        quantity: How many units to add. Must be greater than zero. Defaults to 1.

    Returns:
        The cart line (id, product_name, unit_price, quantity, subtotal), or an
        "error" key explaining why it failed (unknown product, not enough stock).
    """
    payload = {"customer_name": customer_name, "product_id": int(product_id), "quantity": int(quantity)}
    return _call("POST", "/cart/items", json=payload)


# ---------------------------------------------------------------------------
# Tool 06 - remove_cart_item
# ---------------------------------------------------------------------------
def remove_cart_item(item_id: int) -> Dict[str, Any]:
    """Remove one specific line from the shopping cart.

    Args:
        item_id: The cart LINE id (the "id" field of an item returned by
            get_customer_cart), NOT the product id.

    Returns:
        A confirmation message, or an "error" key if the line does not exist.
    """
    return _call("DELETE", f"/cart/items/{int(item_id)}")


# ---------------------------------------------------------------------------
# Tool 07 - clear_customer_cart
# ---------------------------------------------------------------------------
def clear_customer_cart(customer_name: str) -> Dict[str, Any]:
    """Empty the customer's whole shopping cart so they can start over.

    Args:
        customer_name: The customer's WhatsApp ID (phone number) used as the cart owner.

    Returns:
        A confirmation message.
    """
    return _call("DELETE", f"/cart/{quote(customer_name, safe='')}")


# ---------------------------------------------------------------------------
# Tool 08 - checkout_cart
# ---------------------------------------------------------------------------
def checkout_cart(customer_name: str, shipping_address: str) -> Dict[str, Any]:
    """Place the order: confirm the purchase, deduct real stock and create an order number.

    Only call this when the customer explicitly asked to check out AND gave a
    shipping address. Never invent an address.

    Args:
        customer_name: The customer's WhatsApp ID (phone number) used as the cart owner.
        shipping_address: Full delivery address exactly as the customer wrote it.

    Returns:
        The created order (id, total_price, status, shipping_address, items), or an
        "error" key (for example: cart is empty, or an item went out of stock).
    """
    address = (shipping_address or "").strip()
    if not address:
        return {"error": "shipping_address is required to place the order.", "status_code": 400}
    payload = {
        "customer_name": customer_name,
        "customer_phone": customer_name,  # the WhatsApp ID is the phone number
        "shipping_address": address,
    }
    return _call("POST", "/orders/checkout", json=payload)


# ---------------------------------------------------------------------------
# Tool 09 - track_order
# ---------------------------------------------------------------------------
def track_order(order_id: int) -> Dict[str, Any]:
    """Look up the current status of an order and its shipment by order number.

    Args:
        order_id: The numeric order number (for example 104 for order #104).

    Returns:
        The order (id, status, total_price, shipping_address, items), or an
        "error" key if no such order exists.
    """
    return _call("GET", f"/orders/{int(order_id)}")


# ---------------------------------------------------------------------------
# Tool 10 - cancel_order
# ---------------------------------------------------------------------------
def cancel_order(order_id: int) -> Dict[str, Any]:
    """Cancel an active order; reserved quantities are returned to stock automatically.

    Only call this when the customer explicitly asks to cancel.

    Args:
        order_id: The numeric order number to cancel.

    Returns:
        The updated order with status "cancelled", or an "error" key. If the
        order was already cancelled, "already_cancelled" is True and stock is untouched.
    """
    current = _call("GET", f"/orders/{int(order_id)}")
    if "error" in current:
        return current
    if str(current.get("status", "")).lower() == "cancelled":
        return {**current, "already_cancelled": True}
    return _call("PUT", f"/orders/{int(order_id)}/cancel")


# Ordered registry used by the agent and the README table.
ALL_TOOLS = [
    list_categories,
    search_products,
    get_product_details,
    get_customer_cart,
    add_item_to_cart,
    remove_cart_item,
    clear_customer_cart,
    checkout_cart,
    track_order,
    cancel_order,
]
