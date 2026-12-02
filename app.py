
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



