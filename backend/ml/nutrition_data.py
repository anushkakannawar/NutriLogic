"""
NutriLogic — Indian Cuisine Nutritional Database
=================================================
Lookup table mapping common Indian restaurant dishes to their estimated
macronutrient content per standard serving.

Data sources: USDA FoodData Central + ICMR (Indian food composition tables)
All values are per standard restaurant serving unless noted.
"""

from dataclasses import dataclass
from typing import Optional

# ─────────────────────────────────────────────────────────────────────────────
#  Data Model
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class DishNutrition:
    name: str
    calories: float          # kcal per serving
    protein_g: float         # grams
    carbs_g: float           # grams
    fat_g: float             # grams
    fiber_g: float           # grams
    serving_desc: str        # e.g. "1 plate (~300g)"
    category: str            # e.g. "Main Course", "Snack"
    cuisine_type: str        # "North Indian", "South Indian", etc.
    is_vegetarian: bool
    health_index: float      # 0-10 (subjective healthiness score)


# ─────────────────────────────────────────────────────────────────────────────
#  The Nutritional Lookup Table
# ─────────────────────────────────────────────────────────────────────────────

INDIAN_FOOD_DB: dict[str, DishNutrition] = {

    # ═══ North Indian — Main Course ══════════════════════════════════════════
    "butter chicken": DishNutrition(
        name="Butter Chicken", calories=438, protein_g=28, carbs_g=15,
        fat_g=30, fiber_g=2, serving_desc="1 bowl (~250g)",
        category="Main Course", cuisine_type="North Indian",
        is_vegetarian=False, health_index=5.5,
    ),
    "chicken biryani": DishNutrition(
        name="Chicken Biryani", calories=520, protein_g=32, carbs_g=58,
        fat_g=18, fiber_g=3, serving_desc="1 plate (~400g)",
        category="Main Course", cuisine_type="North Indian",
        is_vegetarian=False, health_index=5.0,
    ),
    "mutton biryani": DishNutrition(
        name="Mutton Biryani", calories=580, protein_g=30, carbs_g=60,
        fat_g=22, fiber_g=3, serving_desc="1 plate (~400g)",
        category="Main Course", cuisine_type="North Indian",
        is_vegetarian=False, health_index=4.5,
    ),
    "paneer tikka masala": DishNutrition(
        name="Paneer Tikka Masala", calories=390, protein_g=18, carbs_g=18,
        fat_g=28, fiber_g=3, serving_desc="1 bowl (~250g)",
        category="Main Course", cuisine_type="North Indian",
        is_vegetarian=True, health_index=6.0,
    ),
    "paneer tikka": DishNutrition(
        name="Paneer Tikka", calories=300, protein_g=20, carbs_g=8,
        fat_g=20, fiber_g=1, serving_desc="4 pieces (~150g)",
        category="Starter", cuisine_type="North Indian",
        is_vegetarian=True, health_index=6.5,
    ),
    "dal makhani": DishNutrition(
        name="Dal Makhani", calories=310, protein_g=14, carbs_g=32,
        fat_g=14, fiber_g=8, serving_desc="1 bowl (~250g)",
        category="Main Course", cuisine_type="North Indian",
        is_vegetarian=True, health_index=7.0,
    ),
    "palak paneer": DishNutrition(
        name="Palak Paneer", calories=280, protein_g=16, carbs_g=10,
        fat_g=19, fiber_g=4, serving_desc="1 bowl (~230g)",
        category="Main Course", cuisine_type="North Indian",
        is_vegetarian=True, health_index=7.5,
    ),
    "chole bhature": DishNutrition(
        name="Chole Bhature", calories=650, protein_g=18, carbs_g=85,
        fat_g=24, fiber_g=10, serving_desc="2 bhature + chole (~400g)",
        category="Main Course", cuisine_type="North Indian",
        is_vegetarian=True, health_index=4.0,
    ),
    "rajma chawal": DishNutrition(
        name="Rajma Chawal", calories=420, protein_g=16, carbs_g=68,
        fat_g=8, fiber_g=10, serving_desc="1 plate (~350g)",
        category="Main Course", cuisine_type="North Indian",
        is_vegetarian=True, health_index=7.0,
    ),
    "aloo paratha": DishNutrition(
        name="Aloo Paratha", calories=290, protein_g=6, carbs_g=40,
        fat_g=12, fiber_g=3, serving_desc="2 parathas + curd",
        category="Breakfast", cuisine_type="North Indian",
        is_vegetarian=True, health_index=5.5,
    ),
    "chicken tikka": DishNutrition(
        name="Chicken Tikka", calories=320, protein_g=38, carbs_g=4,
        fat_g=16, fiber_g=1, serving_desc="6 pieces (~200g)",
        category="Starter", cuisine_type="North Indian",
        is_vegetarian=False, health_index=7.0,
    ),

    # ═══ South Indian ════════════════════════════════════════════════════════
    "masala dosa": DishNutrition(
        name="Masala Dosa", calories=415, protein_g=9, carbs_g=62,
        fat_g=14, fiber_g=4, serving_desc="1 dosa with sambar + chutney",
        category="Breakfast", cuisine_type="South Indian",
        is_vegetarian=True, health_index=6.5,
    ),
    "idli sambar": DishNutrition(
        name="Idli Sambar", calories=240, protein_g=9, carbs_g=44,
        fat_g=3, fiber_g=5, serving_desc="3 idli + sambar + chutney",
        category="Breakfast", cuisine_type="South Indian",
        is_vegetarian=True, health_index=8.0,
    ),
    "upma": DishNutrition(
        name="Upma", calories=240, protein_g=6, carbs_g=38,
        fat_g=7, fiber_g=3, serving_desc="1 bowl (~200g)",
        category="Breakfast", cuisine_type="South Indian",
        is_vegetarian=True, health_index=7.0,
    ),
    "rasam rice": DishNutrition(
        name="Rasam Rice", calories=300, protein_g=6, carbs_g=58,
        fat_g=5, fiber_g=2, serving_desc="1 plate (~300g)",
        category="Main Course", cuisine_type="South Indian",
        is_vegetarian=True, health_index=7.5,
    ),
    "fish curry": DishNutrition(
        name="Fish Curry", calories=360, protein_g=32, carbs_g=12,
        fat_g=20, fiber_g=2, serving_desc="1 bowl (~280g)",
        category="Main Course", cuisine_type="South Indian",
        is_vegetarian=False, health_index=7.0,
    ),

    # ═══ Street Food & Snacks ═════════════════════════════════════════════════
    "vada pav": DishNutrition(
        name="Vada Pav", calories=290, protein_g=6, carbs_g=44,
        fat_g=10, fiber_g=2, serving_desc="1 piece",
        category="Snack", cuisine_type="Street Food",
        is_vegetarian=True, health_index=3.5,
    ),
    "pav bhaji": DishNutrition(
        name="Pav Bhaji", calories=450, protein_g=10, carbs_g=62,
        fat_g=18, fiber_g=6, serving_desc="3 pav + bhaji",
        category="Snack", cuisine_type="Street Food",
        is_vegetarian=True, health_index=4.0,
    ),
    "samosa": DishNutrition(
        name="Samosa", calories=260, protein_g=4, carbs_g=32,
        fat_g=13, fiber_g=2, serving_desc="2 pieces",
        category="Snack", cuisine_type="Street Food",
        is_vegetarian=True, health_index=3.5,
    ),
    "pani puri": DishNutrition(
        name="Pani Puri", calories=180, protein_g=3, carbs_g=30,
        fat_g=5, fiber_g=2, serving_desc="8 pieces",
        category="Snack", cuisine_type="Street Food",
        is_vegetarian=True, health_index=4.0,
    ),

    # ═══ Sweets & Desserts ═════════════════════════════════════════════════
    "gulab jamun": DishNutrition(
        name="Gulab Jamun", calories=380, protein_g=5, carbs_g=58,
        fat_g=14, fiber_g=0, serving_desc="3 pieces",
        category="Dessert", cuisine_type="North Indian",
        is_vegetarian=True, health_index=2.0,
    ),
    "kheer": DishNutrition(
        name="Kheer", calories=280, protein_g=7, carbs_g=42,
        fat_g=9, fiber_g=0, serving_desc="1 bowl (~150g)",
        category="Dessert", cuisine_type="North Indian",
        is_vegetarian=True, health_index=3.5,
    ),
    "halwa": DishNutrition(
        name="Halwa", calories=320, protein_g=5, carbs_g=48,
        fat_g=12, fiber_g=2, serving_desc="1 bowl (~150g)",
        category="Dessert", cuisine_type="North Indian",
        is_vegetarian=True, health_index=3.0,
    ),

    # ═══ Healthy / Salads ════════════════════════════════════════════════════
    "dal tadka": DishNutrition(
        name="Dal Tadka", calories=230, protein_g=12, carbs_g=30,
        fat_g=6, fiber_g=8, serving_desc="1 bowl (~250g)",
        category="Main Course", cuisine_type="North Indian",
        is_vegetarian=True, health_index=8.0,
    ),
    "egg bhurji": DishNutrition(
        name="Egg Bhurji", calories=250, protein_g=18, carbs_g=6,
        fat_g=17, fiber_g=1, serving_desc="2 eggs scrambled",
        category="Breakfast", cuisine_type="North Indian",
        is_vegetarian=False, health_index=7.0,
    ),
    "tandoori chicken": DishNutrition(
        name="Tandoori Chicken", calories=280, protein_g=35, carbs_g=5,
        fat_g=13, fiber_g=1, serving_desc="2 pieces (~250g)",
        category="Main Course", cuisine_type="North Indian",
        is_vegetarian=False, health_index=8.0,
    ),
    "sprouts salad": DishNutrition(
        name="Sprouts Salad", calories=120, protein_g=8, carbs_g=18,
        fat_g=1, fiber_g=5, serving_desc="1 bowl (~200g)",
        category="Salad", cuisine_type="Healthy",
        is_vegetarian=True, health_index=9.5,
    ),

    # ═══ Beverages ════════════════════════════════════════════════════════════
    "lassi": DishNutrition(
        name="Lassi", calories=210, protein_g=7, carbs_g=30,
        fat_g=7, fiber_g=0, serving_desc="1 glass (~300ml)",
        category="Beverage", cuisine_type="North Indian",
        is_vegetarian=True, health_index=6.0,
    ),
    "mango shake": DishNutrition(
        name="Mango Shake", calories=300, protein_g=5, carbs_g=52,
        fat_g=8, fiber_g=2, serving_desc="1 glass (~350ml)",
        category="Beverage", cuisine_type="General",
        is_vegetarian=True, health_index=5.0,
    ),
}


# ─────────────────────────────────────────────────────────────────────────────
#  Lookup Helpers
# ─────────────────────────────────────────────────────────────────────────────

def lookup_dish(dish_name: str) -> Optional[DishNutrition]:
    """Case-insensitive lookup. Returns None if not found."""
    key = dish_name.lower().strip()
    return INDIAN_FOOD_DB.get(key)


def fuzzy_lookup(dish_name: str, threshold: float = 0.6) -> list[DishNutrition]:
    """Simple substring-based fuzzy search."""
    key = dish_name.lower().strip()
    results = []
    for db_key, dish in INDIAN_FOOD_DB.items():
        if key in db_key or db_key in key:
            results.append(dish)
    return results


def get_all_dish_names() -> list[str]:
    """Return all dish names in the database."""
    return [dish.name for dish in INDIAN_FOOD_DB.values()]


def get_dishes_by_category(category: str) -> list[DishNutrition]:
    """Filter dishes by category (case-insensitive)."""
    cat = category.lower()
    return [d for d in INDIAN_FOOD_DB.values() if d.category.lower() == cat]


def get_healthy_dishes(min_health_index: float = 7.0) -> list[DishNutrition]:
    """Return dishes above a health index threshold."""
    return [d for d in INDIAN_FOOD_DB.values() if d.health_index >= min_health_index]
