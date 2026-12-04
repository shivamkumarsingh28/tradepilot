import streamlit as st

st.set_page_config(
    page_title="TradePilot | Coming Soon",
    page_icon="🚀",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# Hide Streamlit's default menu, footer and header so only the message shows.
st.markdown(
    """
    <style>
      #MainMenu, footer, header {visibility: hidden;}
      [data-testid="stSidebar"], [data-testid="collapsedControl"] {display: none;}
      .block-container {padding-top: 0; padding-bottom: 0;}
      .wrap {
        min-height: 90vh;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        text-align: center;
        gap: 0.6rem;
      }
      .brand {
        font-size: 1.1rem;
        letter-spacing: 0.25em;
        text-transform: uppercase;
        opacity: 0.7;
      }
      .title {
        font-size: clamp(2.4rem, 8vw, 4.5rem);
        font-weight: 800;
        line-height: 1.1;
        background: linear-gradient(90deg, #2563eb, #7c3aed);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
      }
      .sub {
        font-size: clamp(1.1rem, 3vw, 1.5rem);
        opacity: 0.8;
      }
      .badge {
        margin-top: 1rem;
        padding: 0.5rem 1.4rem;
        border: 1px solid rgba(128, 128, 128, 0.5);
        border-radius: 999px;
        font-size: 1rem;
        opacity: 0.85;
      }
    </style>
    <div class="wrap">
      <div class="brand">TradePilot</div>
      <div class="title">Coming Soon</div>
      <div class="sub">Trading AI Pilot Agent</div>
      <div class="badge">We are currently in the development phase.</div>
    </div>
    """,
    unsafe_allow_html=True,
)
