import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import date
import google.generativeai as genai

# ----------------------------------------------------------------------------
# PAGE CONFIG
# ----------------------------------------------------------------------------
st.set_page_config(
    page_title="AI Nutrition & Diet Planner",
    page_icon="🥗",
    layout="wide",
)

# ----------------------------------------------------------------------------
# GOOGLE GEMINI CONFIGURATION
# ----------------------------------------------------------------------------
GEMINI_AVAILABLE = False
try:
    GOOGLE_API_KEY = st.secrets["GOOGLE_API_KEY"]
    genai.configure(api_key=GOOGLE_API_KEY)
    gemini_model = genai.GenerativeModel("gemini-1.5-flash")
    GEMINI_AVAILABLE = True
except Exception:
    # No key configured yet — app still works with the rule-based engine only.
    GEMINI_AVAILABLE = False


def generate_ai_diet_advice(profile: dict) -> str:
    """Ask Gemini for a short, personalized narrative diet plan & tips,
    on top of the rule-based calorie/macro numbers already calculated."""
    prompt = f"""
You are a certified nutrition assistant. Based on the following user profile,
write a short, encouraging, personalized diet plan summary (150-200 words)
with 3-4 practical tips. Do not repeat raw numbers back verbatim if not needed,
just give useful, actionable, friendly guidance.

Name: {profile['name']}
Age: {profile['age']}
Gender: {profile['gender']}
Weight: {profile['weight']} kg
Height: {profile['height']} cm
BMI: {profile['bmi']:.1f} ({profile['category']})
Activity level: {profile['activity']}
Goal: {profile['goal']}
Dietary preference: {profile['diet_pref']}
Allergies/avoid: {profile['allergies'] or 'None'}
Daily calorie target: {profile['target_calories']} kcal
Protein/Carbs/Fat targets (g): {profile['protein_g']}/{profile['carbs_g']}/{profile['fat_g']}
"""
    response = gemini_model.generate_content(prompt)
    return response.text

# ----------------------------------------------------------------------------
# SESSION STATE
# ----------------------------------------------------------------------------
if "history" not in st.session_state:
    st.session_state.history = []  # stores past calculations for progress tracking

# ----------------------------------------------------------------------------
# FOOD DATABASE (simplified nutrition data per 100g, used by recommendation engine)
# ----------------------------------------------------------------------------
FOOD_DB = {
    "Breakfast": [
        {"name": "Oats with milk & banana", "cal": 350, "protein": 12, "carbs": 60, "fat": 7,  "tags": ["veg"]},
        {"name": "Vegetable poha",            "cal": 300, "protein": 6,  "carbs": 55, "fat": 8,  "tags": ["veg"]},
        {"name": "Egg white omelette + toast","cal": 320, "protein": 24, "carbs": 30, "fat": 10, "tags": ["non-veg"]},
        {"name": "Greek yogurt + berries",    "cal": 280, "protein": 20, "carbs": 30, "fat": 6,  "tags": ["veg"]},
    ],
    "Lunch": [
        {"name": "Grilled chicken + brown rice + salad", "cal": 520, "protein": 42, "carbs": 55, "fat": 12, "tags": ["non-veg"]},
        {"name": "Dal, roti, sabzi & curd",               "cal": 480, "protein": 20, "carbs": 65, "fat": 10, "tags": ["veg"]},
        {"name": "Paneer tikka bowl with quinoa",         "cal": 500, "protein": 28, "carbs": 50, "fat": 18, "tags": ["veg"]},
        {"name": "Fish curry + rice + vegetables",        "cal": 510, "protein": 38, "carbs": 55, "fat": 14, "tags": ["non-veg"]},
    ],
    "Snacks": [
        {"name": "Roasted chana + fruit", "cal": 180, "protein": 8, "carbs": 25, "fat": 4, "tags": ["veg"]},
        {"name": "Protein shake",         "cal": 200, "protein": 24,"carbs": 10, "fat": 4, "tags": ["veg", "non-veg"]},
        {"name": "Mixed nuts (handful)",  "cal": 190, "protein": 6, "carbs": 8,  "fat": 16,"tags": ["veg"]},
    ],
    "Dinner": [
        {"name": "Grilled fish + steamed vegetables",   "cal": 420, "protein": 36, "carbs": 25, "fat": 14, "tags": ["non-veg"]},
        {"name": "Vegetable khichdi + curd",             "cal": 400, "protein": 14, "carbs": 60, "fat": 8,  "tags": ["veg"]},
        {"name": "Tofu stir-fry with noodles",           "cal": 430, "protein": 22, "carbs": 55, "fat": 12, "tags": ["veg"]},
        {"name": "Chicken soup + multigrain bread",      "cal": 380, "protein": 30, "carbs": 35, "fat": 10, "tags": ["non-veg"]},
    ],
}

ACTIVITY_MULTIPLIERS = {
    "Sedentary (little/no exercise)": 1.2,
    "Lightly active (1-3 days/week)": 1.375,
    "Moderately active (3-5 days/week)": 1.55,
    "Very active (6-7 days/week)": 1.725,
    "Extra active (athlete/physical job)": 1.9,
}

GOAL_ADJUSTMENT = {
    "Lose weight": -500,
    "Maintain weight": 0,
    "Gain weight / build muscle": 400,
}

# ----------------------------------------------------------------------------
# CORE AI / RULE-BASED RECOMMENDATION ENGINE
# ----------------------------------------------------------------------------
def calculate_bmr(weight_kg, height_cm, age, gender):
    """Mifflin-St Jeor Equation."""
    if gender == "Male":
        return 10 * weight_kg + 6.25 * height_cm - 5 * age + 5
    else:
        return 10 * weight_kg + 6.25 * height_cm - 5 * age - 161


def calculate_bmi(weight_kg, height_cm):
    height_m = height_cm / 100
    return weight_kg / (height_m ** 2)


def bmi_category(bmi):
    if bmi < 18.5:
        return "Underweight"
    elif bmi < 25:
        return "Normal weight"
    elif bmi < 30:
        return "Overweight"
    else:
        return "Obese"


def macro_split(calories, goal):
    """Return grams of protein/carbs/fat based on goal-specific macro ratios."""
    if goal == "Lose weight":
        ratios = {"protein": 0.35, "carbs": 0.35, "fat": 0.30}
    elif goal == "Gain weight / build muscle":
        ratios = {"protein": 0.30, "carbs": 0.45, "fat": 0.25}
    else:
        ratios = {"protein": 0.25, "carbs": 0.50, "fat": 0.25}

    protein_g = (calories * ratios["protein"]) / 4
    carbs_g = (calories * ratios["carbs"]) / 4
    fat_g = (calories * ratios["fat"]) / 9
    return round(protein_g), round(carbs_g), round(fat_g)


def recommend_meal_plan(target_calories, diet_pref, allergies):
    """Pick one item per meal slot that best fits the remaining calorie budget
    while respecting dietary preference and simple allergy exclusions."""
    allergy_terms = [a.strip().lower() for a in allergies.split(",") if a.strip()]
    plan = {}
    remaining = target_calories

    slots = ["Breakfast", "Lunch", "Snacks", "Dinner"]
    slot_share = {"Breakfast": 0.25, "Lunch": 0.35, "Snacks": 0.15, "Dinner": 0.25}

    for slot in slots:
        candidates = [
            item for item in FOOD_DB[slot]
            if (diet_pref == "No preference" or diet_pref.lower() in item["tags"])
            and not any(term in item["name"].lower() for term in allergy_terms)
        ]
        if not candidates:
            candidates = FOOD_DB[slot]

        budget = target_calories * slot_share[slot]
        best = min(candidates, key=lambda x: abs(x["cal"] - budget))
        plan[slot] = best

    return plan


# ----------------------------------------------------------------------------
# SIDEBAR - USER HEALTH PROFILE INPUT
# ----------------------------------------------------------------------------
st.sidebar.title("🥗 Your Health Profile")
st.sidebar.caption("Enter your details to generate a personalized plan.")

name = st.sidebar.text_input("Name", value="Guest")
age = st.sidebar.number_input("Age (years)", min_value=10, max_value=100, value=25)
gender = st.sidebar.selectbox("Gender", ["Male", "Female"])
weight = st.sidebar.number_input("Weight (kg)", min_value=30.0, max_value=250.0, value=70.0, step=0.5)
height = st.sidebar.number_input("Height (cm)", min_value=100.0, max_value=230.0, value=170.0, step=0.5)

activity = st.sidebar.selectbox("Activity Level", list(ACTIVITY_MULTIPLIERS.keys()))
goal = st.sidebar.selectbox("Fitness Goal", list(GOAL_ADJUSTMENT.keys()))
diet_pref = st.sidebar.selectbox("Dietary Preference", ["No preference", "Veg", "Non-veg"])
allergies = st.sidebar.text_input("Allergies / foods to avoid (comma separated)", value="")

generate = st.sidebar.button("Generate My Diet Plan", type="primary", use_container_width=True)

# ----------------------------------------------------------------------------
# MAIN PAGE
# ----------------------------------------------------------------------------
st.title("AI Nutrition & Diet Planner")
st.write(
    "A personalized, AI-assisted nutrition planner that analyzes your health "
    "profile and generates a customized diet plan, calorie targets, and "
    "nutrient breakdown — instead of relying on generic diet charts."
)

tab1, tab2, tab3 = st.tabs(["📊 Diet Plan", "📈 Progress Dashboard", "ℹ️ About the Project"])

# ---------------------------- TAB 1: DIET PLAN -----------------------------
with tab1:
    if generate or st.session_state.history:
        bmr = calculate_bmr(weight, height, age, gender)
        tdee = bmr * ACTIVITY_MULTIPLIERS[activity]
        target_calories = max(1200, round(tdee + GOAL_ADJUSTMENT[goal]))
        bmi = calculate_bmi(weight, height)
        category = bmi_category(bmi)
        protein_g, carbs_g, fat_g = macro_split(target_calories, goal)
        plan = recommend_meal_plan(target_calories, diet_pref, allergies)

        if generate:
            st.session_state.history.append({
                "date": date.today().isoformat(),
                "weight": weight,
                "bmi": round(bmi, 1),
                "calories": target_calories,
            })

        st.subheader(f"Hello, {name} 👋 — here is your personalized plan")

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("BMI", f"{bmi:.1f}", category)
        c2.metric("BMR", f"{bmr:.0f} kcal")
        c3.metric("Maintenance (TDEE)", f"{tdee:.0f} kcal")
        c4.metric("Daily Target", f"{target_calories} kcal")

        st.markdown("#### Macronutrient Targets")
        macro_df = pd.DataFrame({
            "Macro": ["Protein", "Carbohydrates", "Fat"],
            "Grams": [protein_g, carbs_g, fat_g],
        })
        col_a, col_b = st.columns([1, 1])
        with col_a:
            fig = px.pie(macro_df, names="Macro", values="Grams", hole=0.5,
                         color_discrete_sequence=px.colors.qualitative.Set2)
            fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=300)
            st.plotly_chart(fig, use_container_width=True)
        with col_b:
            st.dataframe(macro_df, hide_index=True, use_container_width=True)
            st.caption("Macro ratios are adjusted automatically based on your selected goal.")

        st.markdown("#### Your Recommended Meal Plan Today")
        plan_cols = st.columns(4)
        total_plan_cal = 0
        for col, (slot, item) in zip(plan_cols, plan.items()):
            total_plan_cal += item["cal"]
            with col:
                st.markdown(f"**{slot}**")
                st.write(item["name"])
                st.caption(f"{item['cal']} kcal • P {item['protein']}g • C {item['carbs']}g • F {item['fat']}g")

        st.info(f"Total planned intake: **{total_plan_cal} kcal** vs target **{target_calories} kcal**")

        if bmi >= 30 or bmi < 16 or age >= 60:
            st.warning(
                "Your profile indicates a health condition that may need medical supervision. "
                "Please consult a certified dietitian or doctor before starting any new diet plan."
            )

        st.markdown("#### 🤖 AI-Generated Personalized Advice")
        if GEMINI_AVAILABLE:
            if st.button("Get AI Diet Advice (Gemini)"):
                with st.spinner("Generating personalized advice..."):
                    try:
                        profile = {
                            "name": name, "age": age, "gender": gender,
                            "weight": weight, "height": height,
                            "bmi": bmi, "category": category,
                            "activity": activity, "goal": goal,
                            "diet_pref": diet_pref, "allergies": allergies,
                            "target_calories": target_calories,
                            "protein_g": protein_g, "carbs_g": carbs_g, "fat_g": fat_g,
                        }
                        advice = generate_ai_diet_advice(profile)
                        st.success(advice)
                    except Exception as e:
                        st.error(f"Couldn't fetch AI advice right now: {e}")
        else:
            st.caption(
                "AI-generated advice is disabled — no `GOOGLE_API_KEY` found in secrets. "
                "The rule-based plan above still works fully without it."
            )
    else:
        st.info("Fill in your details in the sidebar and click **Generate My Diet Plan** to get started.")

# ---------------------------- TAB 2: DASHBOARD ------------------------------
with tab2:
    st.subheader("Progress Tracking")
    if st.session_state.history:
        hist_df = pd.DataFrame(st.session_state.history)
        colx, coly = st.columns(2)
        with colx:
            fig_w = px.line(hist_df, x="date", y="weight", markers=True, title="Weight Over Time (kg)")
            st.plotly_chart(fig_w, use_container_width=True)
        with coly:
            fig_c = px.line(hist_df, x="date", y="calories", markers=True, title="Target Calories Over Time")
            st.plotly_chart(fig_c, use_container_width=True)

        st.markdown("#### Log History")
        st.dataframe(hist_df, hide_index=True, use_container_width=True)

        csv = hist_df.to_csv(index=False).encode("utf-8")
        st.download_button("⬇️ Download Progress Report (CSV)", csv, "progress_report.csv", "text/csv")

        if st.button("Clear History"):
            st.session_state.history = []
            st.rerun()
    else:
        st.info("Generate at least one diet plan to start seeing your progress here.")

# ---------------------------- TAB 3: ABOUT ----------------------------------
with tab3:
    st.subheader("About This Project")
    st.markdown(
        """
**AI Nutrition & Diet Planner** is a project built to address the lack of affordable,
personalized diet guidance. Unlike generic diet charts, it analyzes each user's age,
weight, height, activity level, and fitness goal to compute calorie and macronutrient
targets, and recommends meals that fit that budget.

**Core modules**
- User health profile input
- BMR / TDEE calculation engine (Mifflin-St Jeor equation)
- Goal-based calorie & macro adjustment
- Rule-based meal recommendation engine with dietary preference & allergy filtering
- Progress tracking dashboard with downloadable reports

**Tech stack:** Python, Streamlit, Pandas, Plotly

This app is a lightweight, deployable prototype of the full system described in the
project synopsis (which also outlines a Django/Flask + MySQL backend for a
production-grade version with user accounts and persistent storage).
        """
    )

st.markdown("---")
st.caption("⚠️ This tool provides general wellness guidance and is not a substitute for professional medical or dietetic advice.")
