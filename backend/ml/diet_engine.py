"""
NutriLogic Diet Engine
======================
Dual-model ML pipeline using Intel oneDAL acceleration:
  - Model A: KMeans — cluster users into Health Archetypes
  - Model B: Random Forest — map archetypes to diet plans

Author: NutriLogic Team
"""

# ── Step 1: Intel scikit-learn patch (MUST come first) ──────────────────────
try:
    from sklearnex import patch_sklearn
    patch_sklearn()
    INTEL_ACCELERATED = True
    print("[NutriLogic] ✅ Intel oneDAL acceleration enabled for sklearn")
except ImportError:
    INTEL_ACCELERATED = False
    print("[NutriLogic] ⚠️  intel-extension-for-scikit-learn not found — using standard sklearn")

# ── Step 2: Standard imports ─────────────────────────────────────────────────
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
import joblib
import os
import io
import base64
from pathlib import Path

from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report

# ── Constants ────────────────────────────────────────────────────────────────
MODEL_DIR = Path(__file__).parent / "saved_models"
MODEL_DIR.mkdir(exist_ok=True)

ACTIVITY_MULTIPLIERS = {
    "sedentary":    1.2,
    "light":        1.375,
    "moderate":     1.55,
    "active":       1.725,
    "very_active":  1.9,
}

DIET_TYPES = ["Vegetarian", "Non-Vegetarian", "Vegan", "Keto", "Mediterranean"]

HEALTH_ARCHETYPES = {
    0: "Lean Optimizer",
    1: "Bulk Builder",
    2: "Fat Burner",
    3: "Balanced Maintainer",
    4: "Athletic Performer",
}

DIET_PLANS = {
    "Lean Optimizer":       "High-Protein Low-Carb Plan",
    "Bulk Builder":         "Caloric Surplus Muscle Plan",
    "Fat Burner":           "Caloric Deficit Clean Eating",
    "Balanced Maintainer":  "Mediterranean Balance Plan",
    "Athletic Performer":   "Performance & Recovery Plan",
    "Detox/Recovery":       "Detox & Recovery Plan",
}


# ════════════════════════════════════════════════════════════════════════════
#  PHYSIOLOGY UTILITIES
# ════════════════════════════════════════════════════════════════════════════

def calculate_bmi(weight_kg: float, height_cm: float) -> dict:
    """BMI calculation with WHO classification."""
    height_m = height_cm / 100
    bmi = weight_kg / (height_m ** 2)

    if bmi < 18.5:
        status = "Underweight"
        risk    = "Moderate Risk"
    elif bmi < 25:
        status = "Healthy"
        risk    = "Low Risk"
    elif bmi < 30:
        status = "Overweight"
        risk    = "Moderate Risk"
    else:
        status = "Obese"
        risk    = "High Risk"

    return {"bmi": round(bmi, 2), "status": status, "risk": risk}


def calculate_bmr(age: int, weight_kg: float, height_cm: float, gender: str) -> float:
    """
    Mifflin-St Jeor Equation (most accurate for general population).
      Male   : BMR = 10W + 6.25H − 5A + 5
      Female : BMR = 10W + 6.25H − 5A − 161
    """
    bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age
    if gender.lower() in ("male", "m"):
        bmr += 5
    else:
        bmr -= 161
    return round(bmr, 2)


def calculate_tdee(bmr: float, activity_level: str) -> float:
    """Total Daily Energy Expenditure = BMR × activity multiplier."""
    multiplier = ACTIVITY_MULTIPLIERS.get(activity_level.lower(), 1.55)
    return round(bmr * multiplier, 2)


def calculate_macro_targets(tdee: float, goal: str, diet_type: str) -> dict:
    """
    Compute macro targets (g) based on TDEE, goal, and diet type.
    Calorie density: Protein=4 kcal/g, Carbs=4 kcal/g, Fat=9 kcal/g
    """
    goal_adjustments = {
        "weight_loss":   0.80,
        "maintenance":   1.00,
        "weight_gain":   1.15,
        "muscle_gain":   1.10,
    }
    calorie_target = tdee * goal_adjustments.get(goal.lower(), 1.0)

    # Macro ratios by diet type
    macro_ratios = {
        "keto":            {"protein": 0.30, "fat": 0.65, "carbs": 0.05},
        "vegan":           {"protein": 0.20, "fat": 0.30, "carbs": 0.50},
        "vegetarian":      {"protein": 0.20, "fat": 0.30, "carbs": 0.50},
        "non-vegetarian":  {"protein": 0.30, "fat": 0.30, "carbs": 0.40},
        "mediterranean":   {"protein": 0.20, "fat": 0.35, "carbs": 0.45},
    }
    ratios = macro_ratios.get(diet_type.lower(), {"protein": 0.25, "fat": 0.30, "carbs": 0.45})

    return {
        "calorie_target": round(calorie_target, 0),
        "protein_g":      round((calorie_target * ratios["protein"]) / 4, 1),
        "fat_g":          round((calorie_target * ratios["fat"]) / 9, 1),
        "carbs_g":        round((calorie_target * ratios["carbs"]) / 4, 1),
    }


def calculate_health_score(bmi: float, adherence_pct: float, bmr: float) -> dict:
    """
    Health Grade (0-100):
      - BMI component   (40 pts): best at 22, tapers off both sides
      - Adherence score (40 pts): % of daily calorie target met in healthy range
      - Metabolic score (20 pts): based on BMR normalisation
    """
    # BMI score (40 pts max): peak at BMI 22
    bmi_score = max(0, 40 - abs(bmi - 22) * 2.5)

    # Adherence score (40 pts): 90–110% is perfect
    adherence_score = 0
    if 90 <= adherence_pct <= 110:
        adherence_score = 40
    elif adherence_pct < 90:
        adherence_score = max(0, adherence_pct / 90 * 40)
    else:
        adherence_score = max(0, 40 - (adherence_pct - 110) * 0.8)

    # Metabolic score (20 pts): BMR 1400–2000 is optimal range
    metabolic_score = max(0, 20 - abs(bmr - 1700) / 100)

    total = bmi_score + adherence_score + metabolic_score
    grade = "A" if total >= 85 else "B" if total >= 70 else "C" if total >= 55 else "D"

    return {
        "score": round(min(total, 100), 1),
        "grade": grade,
        "components": {
            "bmi_score":        round(bmi_score, 1),
            "adherence_score":  round(adherence_score, 1),
            "metabolic_score":  round(metabolic_score, 1),
        }
    }


# ════════════════════════════════════════════════════════════════════════════
#  SYNTHETIC DATA GENERATOR  (used to train models if no real data exists)
# ════════════════════════════════════════════════════════════════════════════

def _generate_synthetic_dataset(n_samples: int = 2000) -> pd.DataFrame:
    """
    Generate synthetic user data for initial model training.
    In production, replace with real user data from the DB.
    """
    np.random.seed(42)

    genders       = np.random.choice([0, 1], size=n_samples)          # 0=Female 1=Male
    ages          = np.random.randint(18, 70, size=n_samples)
    weights       = np.random.uniform(45, 120, size=n_samples)
    heights       = np.random.uniform(150, 195, size=n_samples)
    activity_enc  = np.random.randint(0, 5, size=n_samples)           # 0-4 scale
    diet_enc      = np.random.randint(0, 5, size=n_samples)

    # Derived features
    bmis = weights / (heights / 100) ** 2

    # Compute BMR for each row
    bmrs = np.where(
        genders == 1,
        10 * weights + 6.25 * heights - 5 * ages + 5,
        10 * weights + 6.25 * heights - 5 * ages - 161,
    )

    multipliers = [1.2, 1.375, 1.55, 1.725, 1.9]
    tdees = bmrs * np.array([multipliers[a] for a in activity_enc])

    df = pd.DataFrame({
        "age":          ages,
        "weight":       weights,
        "height":       heights,
        "gender_enc":   genders,
        "activity_enc": activity_enc,
        "diet_enc":     diet_enc,
        "bmi":          bmis.round(2),
        "bmr":          bmrs.round(2),
        "tdee":         tdees.round(2),
    })

    return df


# ════════════════════════════════════════════════════════════════════════════
#  MODEL A: KMEANS CLUSTERING (Health Archetypes)
# ════════════════════════════════════════════════════════════════════════════

class HealthArchetypeClusterer:
    """
    KMeans-based clustering to assign users into Health Archetypes.
    Uses Intel oneDAL acceleration when available.
    """

    def __init__(self, n_clusters: int = 5):
        self.n_clusters = n_clusters
        self.scaler     = StandardScaler()
        self.model      = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
        self.is_trained = False
        self.features   = ["age", "weight", "height", "gender_enc",
                           "activity_enc", "diet_enc", "bmi", "bmr", "tdee"]

    def fit(self, df: pd.DataFrame) -> "HealthArchetypeClusterer":
        X = df[self.features].values
        X_scaled = self.scaler.fit_transform(X)
        self.model.fit(X_scaled)
        self.is_trained = True
        return self

    def predict(self, user_features: dict) -> dict:
        """Return cluster id + archetype name for a single user."""
        if not self.is_trained:
            raise RuntimeError("Model not trained. Call fit() first.")

        row = np.array([[
            user_features["age"],
            user_features["weight"],
            user_features["height"],
            user_features["gender_enc"],
            user_features["activity_enc"],
            user_features["diet_enc"],
            user_features["bmi"],
            user_features["bmr"],
            user_features["tdee"],
        ]])
        row_scaled  = self.scaler.transform(row)
        cluster_id  = int(self.model.predict(row_scaled)[0])
        archetype   = HEALTH_ARCHETYPES.get(cluster_id, "Balanced Maintainer")
        return {"cluster_id": cluster_id, "archetype": archetype}

    def elbow_method_data(self, df: pd.DataFrame, k_range: range = range(2, 11)) -> dict:
        """Return inertia values for elbow plot (k vs WCSS)."""
        X_scaled = self.scaler.transform(df[self.features].values)
        inertias = []
        for k in k_range:
            km = KMeans(n_clusters=k, random_state=42, n_init=10)
            km.fit(X_scaled)
            inertias.append(km.inertia_)
        return {"k_values": list(k_range), "inertias": inertias}

    def save(self) -> None:
        joblib.dump(self, MODEL_DIR / "kmeans_clusterer.joblib")

    @classmethod
    def load(cls) -> "HealthArchetypeClusterer":
        path = MODEL_DIR / "kmeans_clusterer.joblib"
        if not path.exists():
            raise FileNotFoundError("KMeans model not found. Run training pipeline first.")
        return joblib.load(path)


# ════════════════════════════════════════════════════════════════════════════
#  MODEL B: RANDOM FOREST CLASSIFIER (Diet Plan Recommendation)
# ════════════════════════════════════════════════════════════════════════════

class DietPlanRecommender:
    """
    Random Forest that maps Health Archetype clusters → Diet Plans.
    Input features include the cluster id + user metabolic & intake data.
    """

    DIET_PLAN_LABELS = [
        "High-Protein Low-Carb Plan",
        "Caloric Surplus Muscle Plan",
        "Caloric Deficit Clean Eating",
        "Mediterranean Balance Plan",
        "Performance & Recovery Plan",
    ]

    def __init__(self):
        self.model      = RandomForestClassifier(n_estimators=150, random_state=42)
        self.label_enc  = LabelEncoder()
        self.scaler     = StandardScaler()
        self.is_trained = False
        self.features   = ["cluster_id", "bmi", "tdee", "age",
                           "activity_enc", "diet_enc", "recent_calorie_ratio"]

    def _build_labeled_dataset(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Assign ground-truth diet plan labels to synthetic clusters.
        Rule engine: cluster_id → label (with noise for realism).
        """
        cluster_to_label = {
            0: "High-Protein Low-Carb Plan",
            1: "Caloric Surplus Muscle Plan",
            2: "Caloric Deficit Clean Eating",
            3: "Mediterranean Balance Plan",
            4: "Performance & Recovery Plan",
        }
        labels = df["cluster_id"].map(cluster_to_label)

        # Inject 10% noise for realism
        noise_mask = np.random.rand(len(df)) < 0.10
        noise_labels = np.random.choice(self.DIET_PLAN_LABELS, size=noise_mask.sum())
        labels.iloc[noise_mask] = noise_labels

        df = df.copy()
        df["Recommended_Diet"] = labels
        df["recent_calorie_ratio"] = np.random.uniform(0.7, 1.4, size=len(df))
        return df

    def fit(self, df: pd.DataFrame) -> "DietPlanRecommender":
        df = self._build_labeled_dataset(df)
        X = df[self.features].values
        y = self.label_enc.fit_transform(df["Recommended_Diet"])
        X_scaled = self.scaler.fit_transform(X)

        X_train, X_test, y_train, y_test = train_test_split(
            X_scaled, y, test_size=0.2, random_state=42
        )
        self.model.fit(X_train, y_train)
        y_pred = self.model.predict(X_test)
        print("\n[NutriLogic] Random Forest Training Report:")
        print(classification_report(y_test, y_pred,
                                    target_names=self.label_enc.classes_))
        self.is_trained = True
        return self

    def predict(self, user_features: dict) -> dict:
        """Predict best diet plan, including a penalty if recent intake is high."""
        if not self.is_trained:
            raise RuntimeError("Model not trained.")

        row = np.array([[
            user_features["cluster_id"],
            user_features["bmi"],
            user_features["tdee"],
            user_features["age"],
            user_features["activity_enc"],
            user_features["diet_enc"],
            user_features["recent_calorie_ratio"],
        ]])
        row_scaled   = self.scaler.transform(row)
        pred_encoded = self.model.predict(row_scaled)[0]
        diet_plan    = self.label_enc.inverse_transform([pred_encoded])[0]

        # ── Behavioral Penalty Loop ───────────────────────────────────────
        # If recent_calorie_ratio > 1.2, override to Detox/Recovery mode
        if user_features["recent_calorie_ratio"] > 1.2:
            diet_plan = "Caloric Deficit Clean Eating"
            detox_mode = True
        else:
            detox_mode = False

        proba = self.model.predict_proba(row_scaled)[0]
        confidence = float(np.max(proba))

        return {
            "diet_plan":   diet_plan,
            "detox_mode":  detox_mode,
            "confidence":  round(confidence * 100, 1),
        }

    def save(self) -> None:
        joblib.dump(self, MODEL_DIR / "rf_recommender.joblib")

    @classmethod
    def load(cls) -> "DietPlanRecommender":
        path = MODEL_DIR / "rf_recommender.joblib"
        if not path.exists():
            raise FileNotFoundError("RF model not found. Run training pipeline first.")
        return joblib.load(path)


# ════════════════════════════════════════════════════════════════════════════
#  VISUALIZATION UTILITIES
# ════════════════════════════════════════════════════════════════════════════

def generate_correlation_heatmap(df: pd.DataFrame) -> str:
    """Generate a base64-encoded PNG correlation heatmap."""
    fig, ax = plt.subplots(figsize=(10, 8))
    numeric_df = df.select_dtypes(include=[np.number])
    corr_matrix = numeric_df.corr()

    sns.heatmap(
        corr_matrix,
        annot=True,
        fmt=".2f",
        cmap="coolwarm",
        center=0,
        square=True,
        linewidths=0.5,
        ax=ax,
    )
    ax.set_title("NutriLogic — Feature Correlation Heatmap", fontsize=14, fontweight="bold")
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=120, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


def generate_elbow_chart(k_values: list, inertias: list) -> str:
    """Generate a base64-encoded PNG elbow method chart."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(k_values, inertias, "bo-", linewidth=2, markersize=8)
    ax.set_xlabel("Number of Clusters (K)", fontsize=12)
    ax.set_ylabel("WCSS / Inertia", fontsize=12)
    ax.set_title("KMeans Elbow Method — Optimal K Selection", fontsize=13, fontweight="bold")
    ax.grid(True, alpha=0.3)

    # Highlight the elbow at K=5
    ax.axvline(x=5, color="red", linestyle="--", label="Selected K=5")
    ax.legend()
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=120, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


# ════════════════════════════════════════════════════════════════════════════
#  TRAINING PIPELINE  (run once)
# ════════════════════════════════════════════════════════════════════════════

def run_training_pipeline() -> dict:
    """
    End-to-end training pipeline:
    1. Generate / load dataset
    2. Train KMeans clusterer
    3. Assign cluster labels to dataset
    4. Train Random Forest recommender
    5. Persist both models
    6. Return heatmap + elbow plot as base64 images
    """
    print("[NutriLogic] Starting training pipeline …")

    df = _generate_synthetic_dataset(n_samples=3000)

    # --- Model A: KMeans ---
    clusterer = HealthArchetypeClusterer(n_clusters=5)
    clusterer.fit(df)

    # Add cluster labels to df for Model B
    df_scaled = clusterer.scaler.transform(df[clusterer.features].values)
    df["cluster_id"] = clusterer.model.predict(df_scaled)

    # --- Model B: Random Forest ---
    recommender = DietPlanRecommender()
    recommender.fit(df)

    # --- Persist ---
    clusterer.save()
    recommender.save()

    # --- Visualisations ---
    elbow_data = clusterer.elbow_method_data(df)
    heatmap_b64 = generate_correlation_heatmap(df)
    elbow_b64   = generate_elbow_chart(elbow_data["k_values"], elbow_data["inertias"])

    print("[NutriLogic] ✅ Training pipeline completed. Models saved.")
    return {
        "status":      "success",
        "heatmap_b64": heatmap_b64,
        "elbow_b64":   elbow_b64,
        "intel_accel": INTEL_ACCELERATED,
    }


# ════════════════════════════════════════════════════════════════════════════
#  SINGLETON MODEL REGISTRY  (lazy-load in FastAPI)
# ════════════════════════════════════════════════════════════════════════════

_clusterer:    HealthArchetypeClusterer | None = None
_recommender:  DietPlanRecommender      | None = None


def get_models() -> tuple[HealthArchetypeClusterer, DietPlanRecommender]:
    """Return (clusterer, recommender), training on first call if needed."""
    global _clusterer, _recommender

    kmeans_path = MODEL_DIR / "kmeans_clusterer.joblib"
    rf_path     = MODEL_DIR / "rf_recommender.joblib"

    if not (kmeans_path.exists() and rf_path.exists()):
        run_training_pipeline()

    if _clusterer is None:
        _clusterer = HealthArchetypeClusterer.load()
    if _recommender is None:
        _recommender = DietPlanRecommender.load()

    return _clusterer, _recommender
