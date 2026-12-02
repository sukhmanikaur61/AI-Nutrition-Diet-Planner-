import streamlit as st
import google.generativeai as genai

st.set_page_config(page_title="AI Nutrition & Diet Planner", page_icon="🥗", layout="centered")

# ---------------- Styling ----------------
st.markdown("""
<style>
.stApp, .main { background-color: #eaf6ec; }
h1 { color: #14532d !important; font-weight: 800; }
h2, h3, h4 { color: #166534 !important; }
p, label, span { color: #1f2937; }
div[data-testid="metric-container"], div[data-testid="stMetric"] {
    background: white; border-radius: 14px; padding: 15px;
    border: 1px solid #cde5d1; box-shadow: 0 3px 10px rgba(0,0,0,.08);
}
div[data-testid="stMetricValue"] { color: #14532d !important; }
.stButton > button {
    background: #2e7d32; color: white !important; border-radius: 10px;
    border: none; font-weight: 600; padding: 10px 20px;
}
.stButton > button:hover { background: #1b5e20; color: white !important; }
section[data-testid="stSidebar"] { background: #dff0e2; }
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span { color: #1f2937 !important; }
.st-key-nutrition_summary {
    background: #d6e9f5 !important;
    padding: 16px !important;
    border-radius: 12px !important;
    border: none !important;
}

.st-key-nutrition_summary [data-testid="stAlert"] {
    background: #d6e9f5 !important;
    border: none !important;
    box-shadow: none !important;
    color: #1f2937 !important;
}

.st-key-nutrition_summary [data-testid="stAlert"] * {
    color: #1f2937 !important;
}
.st-key-ai_advice_section {
    background: #C7F0D3 !important;
    border: none !important;
    padding: 20px !important;
    border-radius: 12px !important;
    box-shadow: none !important;
}

.st-key-ai_advice_section [data-testid="stMarkdown"],
.st-key-ai_advice_section [data-testid="stMarkdownContainer"],
.st-key-ai_advice_section p,
.st-key-ai_advice_section li,
.st-key-ai_advice_section strong,
.st-key-ai_advice_section span {
    color: #1f2937 !important;
    font-family: Arial, sans-serif !important;
}

.st-key-ai_advice_section [data-testid="stAlert"] {
    background: #C7F0D3 !important;
    border: none !important;
    color: #1f2937 !important;
}
input, textarea { border-radius: 8px !important; }
.hero {
    background-image: linear-gradient(rgba(255,255,255,.25), rgba(255,255,255,.25)),
    url("https://images.unsplash.com/photo-1498837167922-ddd27525d352?auto=format&fit=crop&w=1400&q=80");
    background-size: cover; background-position: center; height: 260px;
    border-radius: 20px; display: flex; align-items: center;
    justify-content: center; text-align: center; margin-bottom: 25px;
    box-shadow: 0 5px 15px rgba(0,0,0,.12);
}
.hero-content { background: rgba(255,255,255,.88); padding: 20px 35px; border-radius: 15px; }
.hero-title { font-size: 38px; font-weight: 800; color: #14532d; margin-bottom: 5px; }
.hero-subtitle { font-size: 17px; color: #374151; }
</style>
""", unsafe_allow_html=True)

# ---------------- Gemini setup ----------------
GEMINI_AVAILABLE = False
gemini_model = None
try:
    genai.configure(api_key=st.secrets["GOOGLE_API_KEY"])
    gemini_model = genai.GenerativeModel("gemini-3.1-flash-lite")
    GEMINI_AVAILABLE = True
except Exception:
    GEMINI_AVAILABLE = False

# ---------------- Food database ----------------
FOOD_DB = {
    "Breakfast": [
        {"name": "Oats with milk & banana", "cal": 350, "tags": ["veg"]},
        {"name": "Egg white omelette + toast", "cal": 320, "tags": ["non-veg"]},
        {"name": "Greek yogurt + berries", "cal": 280, "tags": ["veg"]},
    ],
    "Lunch": [
        {"name": "Grilled chicken + brown rice + salad", "cal": 520, "tags": ["non-veg"]},
        {"name": "Dal, roti, sabzi & curd", "cal": 480, "tags": ["veg"]},
        {"name": "Paneer tikka bowl with quinoa", "cal": 500, "tags": ["veg"]},
    ],
    "Snacks": [
        {"name": "Roasted chana + fruit", "cal": 180, "tags": ["veg"]},
        {"name": "Protein shake", "cal": 200, "tags": ["veg", "non-veg"]},
    ],
    "Dinner": [
        {"name": "Grilled fish + steamed vegetables", "cal": 420, "tags": ["non-veg"]},
        {"name": "Vegetable khichdi + curd", "cal": 400, "tags": ["veg"]},
        {"name": "Tofu stir-fry with noodles", "cal": 430, "tags": ["veg"]},
    ],
}

ACTIVITY = {
    "Sedentary": 1.2,
    "Lightly active": 1.375,
    "Moderately active": 1.55,
    "Very active": 1.725,
}
GOAL_ADJ = {"Lose weight": -500, "Maintain weight": 0, "Gain weight / build muscle": 400}
SLOT_SHARE = {"Breakfast": 0.25, "Lunch": 0.35, "Snacks": 0.15, "Dinner": 0.25}


# ---------------- Calculations ----------------
def bmr_calc(w, h, age, gender):
    return 10 * w + 6.25 * h - 5 * age + (5 if gender == "Male" else -161)


def bmi_calc(w, h):
    return w / ((h / 100) ** 2)


def bmi_label(bmi):
    if bmi < 18.5:
        return "Underweight"
    if bmi < 25:
        return "Normal"
    if bmi < 30:
        return "Overweight"
    return "Obese"


def macro_split(cal, goal):
    ratios = {
        "Lose weight": (0.35, 0.35, 0.30),
        "Gain weight / build muscle": (0.30, 0.45, 0.25),
    }.get(goal, (0.25, 0.50, 0.25))
    p, c, f = ratios
    return round(cal * p / 4), round(cal * c / 4), round(cal * f / 9)


def meal_plan(target_cal, diet_pref, allergies):
    banned = [a.strip().lower() for a in allergies.split(",") if a.strip()]
    plan = {}
    for slot, budget_share in SLOT_SHARE.items():
        options = [
            food for food in FOOD_DB[slot]
            if (diet_pref == "No preference" or diet_pref.lower() in food["tags"])
            and not any(b in food["name"].lower() for b in banned)
        ] or FOOD_DB[slot]
        budget = target_cal * budget_share
        plan[slot] = min(options, key=lambda x: abs(x["cal"] - budget))
    return plan


def ai_advice(profile):
    prompt = f"""You are a helpful nutrition assistant. Give practical, general wellness guidance.
Reply with a friendly introduction mentioning age, BMI category and goal; then give
three numbered practical tips, each with a short bold title, and one encouraging closing.
Keep the complete answer around 80-100 words. Be concise and practical.

Age: {profile['age']}, Gender: {profile['gender']}, BMI: {profile['bmi']:.1f} ({profile['label']})
Goal: {profile['goal']}, Activity: {profile['activity']}
Diet preference: {profile['diet_pref']}, Allergies: {profile['allergies'] or 'None'}
Calorie target: {profile['cal']} kcal | Protein/Carbs/Fat (g): {profile['p']}/{profile['c']}/{profile['f']}
"""
    response = gemini_model.generate_content(
        prompt,
        generation_config={"max_output_tokens": 300},
        request_options={"timeout": 30},
    )
    if not response or not getattr(response, "text", None):
        raise RuntimeError("Gemini returned an empty response. Please try again.")
    return response.text


# ---------------- UI ----------------
st.markdown("""
<div class="hero">
    <div class="hero-content">
        <div class="hero-title">🥗 AI Nutrition & Diet Planner</div>
        <div class="hero-subtitle">Personalized nutrition powered by Python + Gemini AI</div>
    </div>
</div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.header("Your Profile")
    name = st.text_input("Name", "Guest")
    age = st.number_input("Age", 10, 100, 25)
    gender = st.selectbox("Gender", ["Male", "Female"])
    weight = st.number_input("Weight (kg)", 30.0, 250.0, 70.0)
    height = st.number_input("Height (cm)", 100.0, 230.0, 170.0)
    activity = st.selectbox("Activity Level", list(ACTIVITY.keys()))
    goal = st.selectbox("Goal", list(GOAL_ADJ.keys()))
    diet_pref = st.selectbox("Diet Preference", ["No preference", "Veg", "Non-veg"])
    allergies = st.text_input("Allergies (comma separated)", "")
    generate = st.button("Generate My Diet Plan", type="primary", use_container_width=True)

if "generated" not in st.session_state:
    st.session_state.generated = False
if "advice" not in st.session_state:
    st.session_state.advice = ""

if generate:
    st.session_state.generated = True
    st.session_state.advice = ""

if st.session_state.generated:
    bmr = bmr_calc(weight, height, age, gender)
    tdee = bmr * ACTIVITY[activity]
    target_cal = max(1200, round(tdee + GOAL_ADJ[goal]))
    bmi = bmi_calc(weight, height)
    label = bmi_label(bmi)
    p, c, f = macro_split(target_cal, goal)
    plan = meal_plan(target_cal, diet_pref, allergies)

    st.subheader(f"Hi {name}, here's your plan 👋")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("BMI", f"{bmi:.1f}", label)
    col2.metric("BMR", f"{bmr:.0f} kcal")
    col3.metric("TDEE", f"{tdee:.0f} kcal")
    col4.metric("Target", f"{target_cal} kcal")
    st.markdown(f"**Macros:** Protein {p}g • Carbs {c}g • Fat {f}g")

    st.markdown("### 📊 Your Nutrition Summary")
    with st.container(key="nutrition_summary"):
        st.info(
            f"Your daily target is **{target_cal} kcal**, "
            f"with approximately **{p}g protein, {c}g carbohydrates and {f}g fat**."
        )

    st.markdown("#### Today's Meal Plan")
    cols = st.columns(4)
    for col, (slot, item) in zip(cols, plan.items()):
        with col:
            st.markdown(f"**{slot}**")
            st.write(item["name"])
            st.caption(f"{item['cal']} kcal")

    st.markdown("### 💡 Why This Plan?")
    st.markdown("""
    <div style="color:#1f2937; font-size:17px; line-height:2;">
    🎯 Based on your fitness goal<br>
    🏃 Adjusted according to your activity level<br>
    🥗 Considers your diet preference<br>
    ⚠️ Checks your entered allergies<br>
    🤖 Provides additional AI-generated guidance
    </div>
    """, unsafe_allow_html=True)

    if bmi >= 30 or bmi < 16 or age >= 60:
        st.warning("Your profile may need medical supervision — please consult a certified dietitian/doctor.")

    st.markdown("#### 🤖 AI-Generated Advice")
    if GEMINI_AVAILABLE:
        if st.button("Get AI Diet Advice (Gemini)"):
            with st.spinner("Generating advice... (up to 30 seconds)"):
                try:
                    profile = {
                        "age": age, "gender": gender, "bmi": bmi, "label": label,
                        "goal": goal, "activity": activity, "diet_pref": diet_pref,
                        "allergies": allergies, "cal": target_cal, "p": p, "c": c, "f": f,
                    }
                    st.session_state.advice = ai_advice(profile)
                except Exception as e:
                    st.session_state.advice = ""
                    st.error(f"AI advice could not be generated: {e}")

        if st.session_state.advice:
            with st.container(key="ai_advice_section"):
                st.markdown(st.session_state.advice)
    else:
        st.caption("Add `GOOGLE_API_KEY` in Streamlit secrets to enable AI advice.")
else:
    st.info("Fill your details in the sidebar and click **Generate My Diet Plan**.")

st.markdown("---")
st.caption("⚠️ General wellness guidance only — not a substitute for professional medical advice.")

