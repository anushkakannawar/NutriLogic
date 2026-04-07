"""
NutriLogic — Master Recommendation Engine
==========================================
The `generate_final_plan()` function ties together:
  1. Physiology calculations (BMI, BMR, TDEE, Health Score)
  2. Health Archetype clustering (KMeans)
  3. Diet plan assignment (Random Forest)
  4. Behavioural penalty loop (order history analysis)
  5. Personalised macro targets per meal
"""

from datetime import datetime
from typing import Any

from .diet_engine import (
    calculate_bmi, calculate_bmr, calculate_tdee,
    calculate_macro_targets, calculate_health_score,
    get_models, ACTIVITY_MULTIPLIERS,
)
from .behavioral_tracker import analyse_order_history, BROWSER_EXTRACTOR_JS
from .nutrition_data import get_all_dish_names, get_healthy_dishes


# ─────────────────────────────────────────────────────────────────────────────
#  Encoder helpers
# ─────────────────────────────────────────────────────────────────────────────

_ACTIVITY_LEVELS = ["sedentary", "light", "moderate", "active", "very_active"]
_DIET_TYPES      = ["vegetarian", "non-vegetarian", "vegan", "keto", "mediterranean"]

def _encode_activity(level: str) -> int:
    key = level.lower().replace("-", "_").replace(" ", "_")
    try:
        return _ACTIVITY_LEVELS.index(key)
    except ValueError:
        return 2  # default: moderate

def _encode_diet(diet: str) -> int:
    key = diet.lower().replace(" ", "-")
    try:
        return _DIET_TYPES.index(key)
    except ValueError:
        return 0


# ─────────────────────────────────────────────────────────────────────────────
#  Meal Plan Templates (per diet archetype)
# ─────────────────────────────────────────────────────────────────────────────

_MEAL_PLANS = {
    "High-Protein Low-Carb Plan": {
        "description": "Focuses on lean proteins and healthy fats while keeping carbs low.",
        "meals": {
            "Breakfast": ["Egg white omelette with vegetables", "Greek yoghurt (plain)", "Black coffee / green tea"],
            "Lunch":     ["Grilled chicken breast with salad", "Dal tadka (small portion)", "Paneer tikka"],
            "Snacks":    ["Handful of almonds", "Boiled eggs (2)", "Sprouts salad"],
            "Dinner":    ["Tandoori chicken / fish curry", "Sautéed spinach with garlic", "Cucumber raita"],
        },
        "avoid": ["Biryani", "Bread / Naan", "Sweets & desserts", "Fruit juices"],
    },
    "Caloric Surplus Muscle Plan": {
        "description": "Higher caloric intake with balanced macros to support muscle synthesis.",
        "meals": {
            "Breakfast": ["Oats with banana and peanut butter", "4 whole eggs scrambled", "Whole-milk lassi"],
            "Lunch":     ["Chicken biryani (large)", "Dal makhani", "Curd / raita"],
            "Snacks":    ["Protein shake + banana", "Peanut butter sandwich", "Mango shake"],
            "Dinner":    ["Mutton curry / paneer gravy", "3 chapati / rice", "Rajma"],
        },
        "avoid": ["Skipping meals", "Low-calorie diets"],
    },
    "Caloric Deficit Clean Eating": {
        "description": "Moderate caloric deficit with nutrient-dense, low-processed foods.",
        "meals": {
            "Breakfast": ["Idli sambar (3 idli)", "Upma with vegetables", "Lemon water"],
            "Lunch":     ["Rasam rice + palak sabji", "Sprouts chaat", "Cucumber slices"],
            "Snacks":    ["Green tea + 4 almonds", "Apple or pear", "Roasted makhana"],
            "Dinner":    ["Dal soup + 1 chapati", "Grilled fish / tofu", "Vegetable stir-fry"],
        },
        "avoid": ["Fried foods", "Chole bhature", "Lassi", "Desserts", "Alcohol"],
        "detox_note": "🌿 Recovery Mode: Extra hydration (3L+), fibre-rich foods prioritised.",
    },
    "Mediterranean Balance Plan": {
        "description": "Olive-oil rich, vegetable-forward eating aligned with Mediterranean principles.",
        "meals": {
            "Breakfast": ["Whole-grain toast + avocado", "Greek yoghurt with berries", "Herbal tea"],
            "Lunch":     ["Rajma chawal (small portion)", "Large green salad with olive oil", "Curd"],
            "Snacks":    ["Mixed nuts (30g)", "Fresh fruit", "Hummus with veg sticks"],
            "Dinner":    ["Grilled fish / palak paneer", "Quinoa or brown rice", "Roasted vegetables"],
        },
        "avoid": ["Processed snacks", "Refined carbs", "Deep-fried items"],
    },
    "Performance & Recovery Plan": {
        "description": "Timed nutrition strategy for athletic performance and recovery.",
        "meals": {
            "Pre-Workout":  ["Banana + peanut butter toast", "Oats with honey"],
            "Breakfast":    ["Egg bhurji with 3 whole eggs", "Multigrain paratha", "Milk 250ml"],
            "Lunch":        ["Chicken tikka masala + 2 chapati", "Dal tadka", "Brown rice"],
            "Post-Workout": ["Whey protein / paneer shake", "Banana"],
            "Dinner":       ["Grilled chicken / fish", "Sweet potato", "Green vegetables"],
        },
        "avoid": ["Alcohol", "Processed sugar", "Skipping post-workout nutrition"],
    },
}


# ─────────────────────────────────────────────────────────────────────────────
#  MASTER RECOMMENDATION ENGINE
# ─────────────────────────────────────────────────────────────────────────────

def generate_final_plan(user_profile: dict, order_data_json: Any = None) -> dict:
    """
    Generate a complete, personalised NutriLogic diet report.

    Parameters
    ----------
    user_profile : dict
        Required keys:
          - age           (int)
          - weight_kg     (float)
          - height_cm     (float)
          - gender        (str)  "male" | "female"
          - activity_level (str) "sedentary"|"light"|"moderate"|"active"|"very_active"
          - diet_type     (str)  "vegetarian"|"non-vegetarian"|"vegan"|"keto"|"mediterranean"
          - goal          (str)  "weight_loss"|"maintenance"|"weight_gain"|"muscle_gain"
        Optional:
          - name          (str)
          - health_conditions (list[str])
          - dietary_restrictions (list[str])
          - calorie_adherence_pct (float, 0-100) — how well user met targets recently

    order_data_json : list | str | None
        Swiggy/Zomato order history (from the browser extractor).
        If None, behavioural analysis is skipped.

    Returns
    -------
    dict  — structured diet report (JSON-serialisable)
    """

    # ── Step 1: Extract & validate profile ───────────────────────────────────
    name            = user_profile.get("name", "User")
    age             = int(user_profile["age"])
    weight          = float(user_profile["weight_kg"])
    height          = float(user_profile["height_cm"])
    gender          = user_profile["gender"].lower()
    activity_level  = user_profile.get("activity_level", "moderate")
    diet_type       = user_profile.get("diet_type", "vegetarian")
    goal            = user_profile.get("goal", "maintenance")
    adherence_pct   = float(user_profile.get("calorie_adherence_pct", 85))

    # ── Step 2: Physiology calculations ──────────────────────────────────────
    bmi_data    = calculate_bmi(weight, height)
    bmr         = calculate_bmr(age, weight, height, gender)
    tdee        = calculate_tdee(bmr, activity_level)
    macros      = calculate_macro_targets(tdee, goal, diet_type)
    health_info = calculate_health_score(bmi_data["bmi"], adherence_pct, bmr)

    # ── Step 3: Encode features for ML ───────────────────────────────────────
    activity_enc = _encode_activity(activity_level)
    diet_enc     = _encode_diet(diet_type)

    # ── Step 4: Behavioural penalty loop ─────────────────────────────────────
    if order_data_json:
        penalty_report = analyse_order_history(order_data_json, user_tdee=tdee)
    else:
        penalty_report = {
            "recent_calories":         0.0,
            "user_tdee":               tdee,
            "calorie_ratio":           1.0,
            "detox_mode":              False,
            "adjusted_calorie_target": tdee,
            "penalty_message":         "No order history provided.",
            "recovery_tips":           [],
        }

    recent_calorie_ratio = penalty_report["calorie_ratio"]
    calorie_target       = penalty_report["adjusted_calorie_target"]

    # ── Step 5: ML Predictions ───────────────────────────────────────────────
    clusterer, recommender = get_models()

    ml_features = {
        "age":          age,
        "weight":       weight,
        "height":       height,
        "gender_enc":   1 if gender in ("male", "m") else 0,
        "activity_enc": activity_enc,
        "diet_enc":     diet_enc,
        "bmi":          bmi_data["bmi"],
        "bmr":          bmr,
        "tdee":         tdee,
    }
    cluster_result = clusterer.predict(ml_features)

    rf_features = {
        **ml_features,
        "cluster_id":            cluster_result["cluster_id"],
        "recent_calorie_ratio":  recent_calorie_ratio,
    }
    diet_result = recommender.predict(rf_features)

    diet_plan_key = diet_result["diet_plan"]
    plan_template = _MEAL_PLANS.get(diet_plan_key, _MEAL_PLANS["Mediterranean Balance Plan"])

    # ── Step 6: Adjust macros for detox mode ─────────────────────────────────
    if diet_result["detox_mode"] or recent_calorie_ratio > 1.2:
        adjusted_macros = {
            "calorie_target": calorie_target,
            "protein_g":      round(macros["protein_g"] * 1.10, 1),   # more protein
            "fat_g":          round(macros["fat_g"] * 0.80, 1),        # less fat
            "carbs_g":        round(macros["carbs_g"] * 0.75, 1),      # fewer carbs
        }
    else:
        adjusted_macros = macros
        adjusted_macros["calorie_target"] = calorie_target

    # ── Step 7: Healthy food suggestions ─────────────────────────────────────
    healthy_dishes = get_healthy_dishes(min_health_index=7.5)
    suggestions = [
        {"name": d.name, "calories": d.calories, "protein_g": d.protein_g,
         "health_index": d.health_index}
        for d in healthy_dishes[:8]
    ]

    # ── Step 8: Compose the final report ─────────────────────────────────────
    report = {
        "metadata": {
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "user_name":    name,
            "version":      "1.0.0",
        },

        "health_profile": {
            "bmi":             bmi_data["bmi"],
            "bmi_status":      bmi_data["status"],
            "health_risk":     bmi_data["risk"],
            "bmr":             bmr,
            "tdee":            tdee,
            "health_score":    health_info["score"],
            "health_grade":    health_info["grade"],
            "score_breakdown": health_info["components"],
        },

        "ml_analysis": {
            "health_archetype":  cluster_result["archetype"],
            "cluster_id":        cluster_result["cluster_id"],
            "recommended_plan":  diet_plan_key,
            "plan_confidence":   diet_result["confidence"],
            "detox_mode_active": diet_result["detox_mode"],
        },

        "nutrition_targets": {
            "daily_calories":  adjusted_macros["calorie_target"],
            "protein_g":       adjusted_macros["protein_g"],
            "fat_g":           adjusted_macros["fat_g"],
            "carbs_g":         adjusted_macros["carbs_g"],
            "meal_split": {
                "breakfast_kcal": round(adjusted_macros["calorie_target"] * 0.25, 0),
                "lunch_kcal":     round(adjusted_macros["calorie_target"] * 0.35, 0),
                "snacks_kcal":    round(adjusted_macros["calorie_target"] * 0.15, 0),
                "dinner_kcal":    round(adjusted_macros["calorie_target"] * 0.25, 0),
            },
        },

        "diet_plan": {
            "name":         diet_plan_key,
            "description":  plan_template.get("description", ""),
            "meals":        plan_template.get("meals", {}),
            "foods_to_avoid": plan_template.get("avoid", []),
            "detox_note":   plan_template.get("detox_note", ""),
        },

        "behavioral_analysis": {
            "order_history_analysed": order_data_json is not None,
            **{k: v for k, v in penalty_report.items() if k != "nutrition_window"},
            "recent_nutrition_breakdown": penalty_report.get("nutrition_window", {}),
        },

        "healthy_food_suggestions": suggestions,

        "activity_summary": {
            "activity_level": activity_level,
            "goal":           goal,
            "diet_type":      diet_type,
            "multiplier":     ACTIVITY_MULTIPLIERS.get(activity_level.lower(), 1.55),
        },
    }

    return report


# ─────────────────────────────────────────────────────────────────────────────
#  Helper: Return JS extractor snippet
# ─────────────────────────────────────────────────────────────────────────────

def get_browser_extractor_js() -> str:
    """Return the JavaScript snippet users run in their browser console."""
    return BROWSER_EXTRACTOR_JS
