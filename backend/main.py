"""
NutriLogic — FastAPI Application
==================================
REST API server exposing all NutriLogic functionality.
Run with: uvicorn main:app --reload --port 8000
"""

import uvicorn
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Any, Optional
import asyncio

from ml.diet_engine import (
    run_training_pipeline,
    calculate_bmi, calculate_bmr, calculate_tdee,
    calculate_macro_targets, calculate_health_score,
    INTEL_ACCELERATED, get_models,
)
from ml.recommendation_engine import generate_final_plan, get_browser_extractor_js
from ml.behavioral_tracker import analyse_order_history
from ml.nutrition_data import (
    INDIAN_FOOD_DB, lookup_dish, fuzzy_lookup,
    get_all_dish_names, get_healthy_dishes, get_dishes_by_category,
)


# ─────────────────────────────────────────────────────────────────────────────
#  App Setup
# ─────────────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="NutriLogic API",
    description="Personalized Diet Recommendation & Behavioral Tracker System",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────────────────────────────────────────
#  Startup: Train models
# ─────────────────────────────────────────────────────────────────────────────

_training_complete = {"done": False, "result": None}

@app.on_event("startup")
async def startup_event():
    """Train/load ML models in the background on startup."""
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, get_models)
    _training_complete["done"] = True
    print("[NutriLogic] ✅ API ready — models loaded")


# ─────────────────────────────────────────────────────────────────────────────
#  Pydantic Schemas
# ─────────────────────────────────────────────────────────────────────────────

class UserProfileRequest(BaseModel):
    name: Optional[str] = "User"
    age: int = Field(..., ge=10, le=100)
    weight_kg: float = Field(..., ge=20, le=300)
    height_cm: float = Field(..., ge=100, le=250)
    gender: str = Field(..., pattern="^(male|female|other)$")
    activity_level: str = Field("moderate", pattern="^(sedentary|light|moderate|active|very_active)$")
    diet_type: str = Field("vegetarian", pattern="^(vegetarian|non-vegetarian|vegan|keto|mediterranean)$")
    goal: str = Field("maintenance", pattern="^(weight_loss|maintenance|weight_gain|muscle_gain)$")
    calorie_adherence_pct: Optional[float] = Field(85, ge=0, le=150)
    health_conditions: Optional[list[str]] = []
    dietary_restrictions: Optional[list[str]] = []


class OrderAnalysisRequest(BaseModel):
    user_tdee: float = Field(..., ge=800, le=6000)
    order_data: Any = Field(..., description="JSON array of order objects from Swiggy/Zomato")
    window_hours: int = Field(24, ge=1, le=168)


class RecommendationRequest(BaseModel):
    user_profile: UserProfileRequest
    order_data: Optional[Any] = None


class BMIRequest(BaseModel):
    weight_kg: float = Field(..., ge=20, le=300)
    height_cm: float = Field(..., ge=100, le=250)


class CalcRequest(BaseModel):
    age: int = Field(..., ge=10, le=100)
    weight_kg: float = Field(..., ge=20, le=300)
    height_cm: float = Field(..., ge=100, le=250)
    gender: str = Field(..., pattern="^(male|female|other)$")
    activity_level: str = Field("moderate")
    goal: str = Field("maintenance")
    diet_type: str = Field("vegetarian")
    calorie_adherence_pct: Optional[float] = 85


# ─────────────────────────────────────────────────────────────────────────────
#  Status & Health
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/", tags=["Status"])
def root():
    return {
        "service": "NutriLogic API",
        "version": "1.0.0",
        "status":  "healthy",
        "intel_acceleration": INTEL_ACCELERATED,
        "models_ready": _training_complete["done"],
    }


@app.get("/health", tags=["Status"])
def health_check():
    return {"status": "ok", "models_ready": _training_complete["done"]}


@app.post("/api/train", tags=["Admin"])
async def trigger_training(background_tasks: BackgroundTasks):
    """Force retrain both ML models."""
    def _train():
        run_training_pipeline()
        _training_complete["done"] = True

    background_tasks.add_task(_train)
    return {"message": "Training started in background"}


# ─────────────────────────────────────────────────────────────────────────────
#  Physiology Calculations
# ─────────────────────────────────────────────────────────────────────────────

@app.post("/api/calculate/bmi", tags=["Physiology"])
def api_calculate_bmi(req: BMIRequest):
    return calculate_bmi(req.weight_kg, req.height_cm)


@app.post("/api/calculate/metrics", tags=["Physiology"])
def api_calculate_metrics(req: CalcRequest):
    """Calculate BMI, BMR, TDEE, Macros, and Health Score."""
    bmi_data    = calculate_bmi(req.weight_kg, req.height_cm)
    bmr         = calculate_bmr(req.age, req.weight_kg, req.height_cm, req.gender)
    tdee        = calculate_tdee(bmr, req.activity_level)
    macros      = calculate_macro_targets(tdee, req.goal, req.diet_type)
    health_info = calculate_health_score(
        bmi_data["bmi"],
        req.calorie_adherence_pct or 85,
        bmr
    )
    return {
        "bmi":          bmi_data,
        "bmr":          bmr,
        "tdee":         tdee,
        "macros":       macros,
        "health_score": health_info,
    }


# ─────────────────────────────────────────────────────────────────────────────
#  Master Recommendation Engine
# ─────────────────────────────────────────────────────────────────────────────

@app.post("/api/recommend", tags=["Recommendation"])
async def api_recommend(req: RecommendationRequest):
    """
    Generate a complete personalised diet plan.
    Accepts optional Swiggy/Zomato order history for behavioral analysis.
    """
    try:
        plan = generate_final_plan(
            user_profile=req.user_profile.model_dump(),
            order_data_json=req.order_data,
        )
        return plan
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/recommend/quick", tags=["Recommendation"])
async def api_quick_recommend(profile: UserProfileRequest):
    """Quick recommendation without order history."""
    try:
        plan = generate_final_plan(user_profile=profile.model_dump())
        return plan
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# ─────────────────────────────────────────────────────────────────────────────
#  Behavioral Tracker
# ─────────────────────────────────────────────────────────────────────────────

@app.post("/api/tracker/analyse", tags=["Behavioral Tracker"])
def api_analyse_orders(req: OrderAnalysisRequest):
    """Analyse Swiggy/Zomato order data and compute penalty report."""
    try:
        result = analyse_order_history(
            order_data=req.order_data,
            user_tdee=req.user_tdee,
            window_hours=req.window_hours,
        )
        return result
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/tracker/extractor-js", tags=["Behavioral Tracker"])
def api_get_extractor_js():
    """Return the JavaScript snippet for browser order extraction."""
    return {"javascript": get_browser_extractor_js()}


# ─────────────────────────────────────────────────────────────────────────────
#  Nutrition Database
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/api/nutrition/dishes", tags=["Nutrition DB"])
def api_list_dishes():
    """Return all dish names in the Indian cuisine database."""
    return {"dishes": get_all_dish_names(), "count": len(INDIAN_FOOD_DB)}


@app.get("/api/nutrition/dish/{dish_name}", tags=["Nutrition DB"])
def api_get_dish(dish_name: str):
    """Look up nutritional info for a specific dish."""
    dish = lookup_dish(dish_name)
    if not dish:
        # Try fuzzy search
        results = fuzzy_lookup(dish_name)
        if results:
            return {
                "found": False,
                "fuzzy_matches": [{"name": d.name, "calories": d.calories} for d in results],
            }
        raise HTTPException(status_code=404, detail=f"Dish '{dish_name}' not found")

    return {
        "found": True,
        "dish": {
            "name":           dish.name,
            "calories":       dish.calories,
            "protein_g":      dish.protein_g,
            "carbs_g":        dish.carbs_g,
            "fat_g":          dish.fat_g,
            "fiber_g":        dish.fiber_g,
            "serving_desc":   dish.serving_desc,
            "category":       dish.category,
            "cuisine_type":   dish.cuisine_type,
            "is_vegetarian":  dish.is_vegetarian,
            "health_index":   dish.health_index,
        }
    }


@app.get("/api/nutrition/healthy", tags=["Nutrition DB"])
def api_healthy_dishes(min_health_index: float = 7.0):
    """Return dishes above a health index threshold."""
    dishes = get_healthy_dishes(min_health_index)
    return {
        "dishes": [
            {"name": d.name, "calories": d.calories, "protein_g": d.protein_g,
             "health_index": d.health_index, "category": d.category}
            for d in dishes
        ]
    }


@app.get("/api/nutrition/category/{category}", tags=["Nutrition DB"])
def api_dishes_by_category(category: str):
    dishes = get_dishes_by_category(category)
    return {"category": category, "dishes": [d.name for d in dishes]}


# ─────────────────────────────────────────────────────────────────────────────
#  Visualisations
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/api/visualise/heatmap", tags=["Visualisation"])
async def api_heatmap():
    """Return a base64-encoded correlation heatmap PNG."""
    try:
        from ml.diet_engine import _generate_synthetic_dataset, generate_correlation_heatmap
        df = _generate_synthetic_dataset(500)
        b64 = generate_correlation_heatmap(df)
        return {"image_b64": b64, "format": "png", "encoding": "base64"}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/visualise/elbow", tags=["Visualisation"])
async def api_elbow():
    """Return a base64-encoded KMeans elbow chart PNG."""
    try:
        from ml.diet_engine import (
            _generate_synthetic_dataset, generate_elbow_chart,
            HealthArchetypeClusterer,
        )
        df = _generate_synthetic_dataset(500)
        c  = HealthArchetypeClusterer(n_clusters=5)
        c.fit(df)
        data = c.elbow_method_data(df)
        b64  = generate_elbow_chart(data["k_values"], data["inertias"])
        return {"image_b64": b64, "format": "png", "encoding": "base64"}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# ─────────────────────────────────────────────────────────────────────────────
#  Entry Point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
