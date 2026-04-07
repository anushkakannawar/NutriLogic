"""
NutriLogic — Behavioral Tracker Module
=======================================
Ingests Swiggy/Zomato order history (JSON) and calculates:
  - Total calories consumed in the last 24 / 48 hours
  - Macro breakdown from recent orders
  - The "Penalty Loop": triggers Detox/Recovery mode if TDEE is exceeded

JavaScript extractor snippet is also provided here as a constant string
(documented for users to run in browser console on Swiggy / Zomato order pages).
"""

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from .nutrition_data import lookup_dish, fuzzy_lookup, DishNutrition


# ─────────────────────────────────────────────────────────────────────────────
#  Browser Extractor JavaScript (for documentation / API return)
# ─────────────────────────────────────────────────────────────────────────────

BROWSER_EXTRACTOR_JS = r"""
// ============================================================
//  NutriLogic — Swiggy / Zomato Order Extractor
//  Run this in the browser DevTools console (F12) while on
//  your Orders page on Swiggy or Zomato.
//  The script collects visible order data and formats it as
//  JSON that you can paste into the NutriLogic Tracker.
// ============================================================
(function extractNutriLogicOrders() {
  const orders = [];

  // ── Swiggy Order Page ──────────────────────────────────────
  const swiggyCards = document.querySelectorAll('[data-testid="order-card"]');
  if (swiggyCards.length > 0) {
    swiggyCards.forEach(card => {
      const restaurant = card.querySelector('._3YP9Y')?.innerText?.trim()
                      || card.querySelector('[class*="restaurant"]')?.innerText?.trim()
                      || "Unknown";
      const dateText = card.querySelector('._2FKnc')?.innerText?.trim()
                    || card.querySelector('[class*="date"]')?.innerText?.trim()
                    || new Date().toISOString();
      const items = [...card.querySelectorAll('[class*="item"]')].map(el =>
        el.innerText.trim().toLowerCase()
      ).filter(t => t.length > 2 && t.length < 60);

      if (items.length > 0) {
        orders.push({ restaurant, timestamp: dateText, items });
      }
    });
  }

  // ── Zomato Order Page ──────────────────────────────────────
  const zomatoCards = document.querySelectorAll('[class*="sc-"][class*="order"]');
  if (zomatoCards.length > 0) {
    zomatoCards.forEach(card => {
      const restaurant = card.querySelector('[class*="restaurantName"]')?.innerText?.trim()
                      || "Unknown";
      const dateText = card.querySelector('[class*="ordered-on"]')?.innerText?.trim()
                    || new Date().toISOString();
      const items = [...card.querySelectorAll('[class*="item"]')].map(el =>
        el.innerText.trim().toLowerCase()
      ).filter(t => t.length > 2 && t.length < 60);

      if (items.length > 0) {
        orders.push({ restaurant, timestamp: dateText, items });
      }
    });
  }

  if (orders.length === 0) {
    alert("No orders found. Make sure you are on your Orders history page!");
    return;
  }

  const jsonOutput = JSON.stringify(orders, null, 2);
  console.log("=== NutriLogic Order Data ===");
  console.log(jsonOutput);

  // Copy to clipboard automatically
  navigator.clipboard.writeText(jsonOutput).then(() => {
    alert(`Copied ${orders.length} order(s) to clipboard! Paste into NutriLogic.`);
  }).catch(() => {
    alert(`Extracted ${orders.length} order(s). Check the console to copy the JSON.`);
  });

  return jsonOutput;
})();
"""


# ─────────────────────────────────────────────────────────────────────────────
#  Order Data Models
# ─────────────────────────────────────────────────────────────────────────────

class OrderEntry:
    """Represents a single restaurant order with parsed timestamp."""
    def __init__(self, restaurant: str, timestamp: str, items: list[str]):
        self.restaurant = restaurant
        self.items = [i.strip().lower() for i in items]
        try:
            # Try ISO format first
            self.timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            # Try common date formats from Swiggy/Zomato
            for fmt in ["%d %b %Y", "%B %d, %Y", "%d/%m/%Y %H:%M"]:
                try:
                    naive = datetime.strptime(timestamp, fmt)
                    self.timestamp = naive.replace(tzinfo=timezone.utc)
                    break
                except ValueError:
                    continue
            else:
                self.timestamp = datetime.now(tz=timezone.utc)


# ─────────────────────────────────────────────────────────────────────────────
#  Behavioral Tracker
# ─────────────────────────────────────────────────────────────────────────────

class BehavioralTracker:
    """
    Ingests order history JSON and computes:
      - Nutrition totals for the last 24h and 48h windows
      - The penalty ratio: recent_calories / TDEE
      - Personalised recovery recommendations

    The "Penalty Loop":
      if recent_calorie_ratio > 1.2  →  Detox/Recovery mode
        • Next-day calorie target   = TDEE × 0.80  (20% reduction)
        • Macro advice shifts toward high-fibre, low-fat choices
    """

    DETOX_THRESHOLD = 1.20     # 20% above TDEE triggers detox mode
    PENALTY_FACTOR  = 0.80     # reduce next-day target by 20%

    def __init__(self, user_tdee: float):
        self.user_tdee = user_tdee
        self.orders:    list[OrderEntry] = []

    # ── Ingestion ────────────────────────────────────────────────────────────

    def ingest_json(self, order_json: str | list | dict) -> int:
        """
        Parse order history.
        Accepts:
          - raw JSON string
          - list of order dicts  e.g. [{"restaurant":..,"timestamp":..,"items":[..]}]
          - single order dict
        Returns number of orders successfully parsed.
        """
        if isinstance(order_json, str):
            try:
                data = json.loads(order_json)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON: {exc}") from exc
        else:
            data = order_json

        if isinstance(data, dict):
            data = [data]

        parsed = 0
        for entry in data:
            try:
                order = OrderEntry(
                    restaurant=entry.get("restaurant", "Unknown"),
                    timestamp=str(entry.get("timestamp", "")),
                    items=entry.get("items", []),
                )
                self.orders.append(order)
                parsed += 1
            except Exception:
                pass  # skip malformed entries

        return parsed

    # ── Windowed Nutrition ───────────────────────────────────────────────────

    def _get_orders_in_window(self, hours: int) -> list[OrderEntry]:
        """Return orders placed within the last `hours` hours."""
        cutoff = datetime.now(tz=timezone.utc) - timedelta(hours=hours)
        return [o for o in self.orders if o.timestamp >= cutoff]

    def _resolve_item_nutrition(self, item_name: str) -> DishNutrition | None:
        """Exact match first, then fuzzy match."""
        dish = lookup_dish(item_name)
        if dish:
            return dish
        fuzzy = fuzzy_lookup(item_name)
        return fuzzy[0] if fuzzy else None

    def compute_nutrition_window(self, hours: int = 24) -> dict:
        """
        Aggregate macros from all orders in the specified window.
        Unknown dishes are flagged for manual review.
        """
        window_orders = self._get_orders_in_window(hours)

        total = {
            "calories":  0.0,
            "protein_g": 0.0,
            "carbs_g":   0.0,
            "fat_g":     0.0,
            "fiber_g":   0.0,
        }
        matched_items:   list[dict] = []
        unmatched_items: list[str]  = []

        for order in window_orders:
            for item_name in order.items:
                dish = self._resolve_item_nutrition(item_name)
                if dish:
                    total["calories"]  += dish.calories
                    total["protein_g"] += dish.protein_g
                    total["carbs_g"]   += dish.carbs_g
                    total["fat_g"]     += dish.fat_g
                    total["fiber_g"]   += dish.fiber_g
                    matched_items.append({
                        "name":     dish.name,
                        "calories": dish.calories,
                        "protein":  dish.protein_g,
                        "carbs":    dish.carbs_g,
                        "fat":      dish.fat_g,
                    })
                else:
                    unmatched_items.append(item_name)

        return {
            "window_hours":    hours,
            "order_count":     len(window_orders),
            "item_count":      sum(len(o.items) for o in window_orders),
            "totals":          {k: round(v, 1) for k, v in total.items()},
            "matched_items":   matched_items,
            "unmatched_items": unmatched_items,
        }

    # ── The Penalty Loop ─────────────────────────────────────────────────────

    def compute_penalty(self, window_hours: int = 24) -> dict:
        """
        Core behavioral feedback loop:
          1. Calculate recent calorie intake vs TDEE
          2. Compute penalty ratio
          3. If ratio > threshold → trigger detox mode

        Returns a structured penalty report used by the recommendation engine.
        """
        nutrition = self.compute_nutrition_window(window_hours)
        recent_calories = nutrition["totals"]["calories"]
        ratio = recent_calories / self.user_tdee if self.user_tdee > 0 else 1.0

        detox_active = ratio > self.DETOX_THRESHOLD

        if detox_active:
            adjusted_target   = round(self.user_tdee * self.PENALTY_FACTOR, 0)
            penalty_message   = (
                f"🚨 Detox Mode Activated! You consumed {recent_calories:.0f} kcal "
                f"in the last {window_hours}h — {ratio*100:.0f}% of your TDEE "
                f"({self.user_tdee:.0f} kcal). Tomorrow's target has been reduced by "
                f"20% to {adjusted_target:.0f} kcal."
            )
            recovery_tips = [
                "Drink 3–4 litres of water today",
                "Prioritise high-fibre vegetables (spinach, broccoli, cucumber)",
                "Avoid added sugar and processed snacks",
                "Consider a light evening walk (30 min)",
                "Opt for khichdi or dal soup for dinner",
            ]
        else:
            adjusted_target = self.user_tdee
            penalty_message = (
                f"✅ Intake looks good! {recent_calories:.0f} kcal consumed in the "
                f"last {window_hours}h ({ratio*100:.0f}% of your TDEE)."
            )
            recovery_tips = []

        return {
            "recent_calories":       round(recent_calories, 1),
            "user_tdee":             self.user_tdee,
            "calorie_ratio":         round(ratio, 3),
            "detox_mode":            detox_active,
            "adjusted_calorie_target": adjusted_target,
            "penalty_message":       penalty_message,
            "recovery_tips":         recovery_tips,
            "nutrition_window":      nutrition,
        }


# ─────────────────────────────────────────────────────────────────────────────
#  Convenience Function (used by the Master Engine)
# ─────────────────────────────────────────────────────────────────────────────

def analyse_order_history(order_data: Any, user_tdee: float, window_hours: int = 24) -> dict:
    """
    One-shot analysis of order data.
    Returns full penalty report including nutrition window breakdown.
    """
    tracker = BehavioralTracker(user_tdee=user_tdee)
    tracker.ingest_json(order_data)
    return tracker.compute_penalty(window_hours=window_hours)
