"""
Food Safety & Health Analyzer - Main Application
Streamlit app for analyzing food products, scanning barcodes, and providing health insights.
"""

import streamlit as st
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Set page configuration
st.set_page_config(
    page_title="Food Safety & Health Analyzer",
    page_icon="🍽️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 3rem;
        font-weight: bold;
        color: #388E3C;
        text-align: center;
        margin-bottom: 1rem;
    }
    .sub-header {
        font-size: 1.2rem;
        color: #666;
        text-align: center;
        margin-bottom: 2rem;
    }
    .feature-card {
        background-color: #f0f2f6;
        padding: 1.5rem;
        border-radius: 10px;
        border-left: 5px solid #388E3C;
        margin-bottom: 1rem;
    }
</style>
""", unsafe_allow_html=True)

# Main header
st.markdown('<h1 class="main-header">🍽️ Food Safety & Health Analyzer</h1>', unsafe_allow_html=True)
st.markdown('<p class="sub-header">Your comprehensive tool for food analysis, safety alerts, and nutritional insights</p>', unsafe_allow_html=True)

# Welcome section
st.markdown("---")

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("""
    <div class="feature-card">
        <h3>📸 Analyze Food Labels</h3>
        <p>Upload images of food labels for AI-powered nutritional analysis and health insights.</p>
    </div>
    """, unsafe_allow_html=True)

with col2:
    st.markdown("""
    <div class="feature-card">
        <h3>🔍 Scan Barcodes</h3>
        <p>Scan product barcodes to fetch detailed information from global food databases.</p>
    </div>
    """, unsafe_allow_html=True)

with col3:
    st.markdown("""
    <div class="feature-card">
        <h3>📰 Safety Alerts</h3>
        <p>Get real-time safety news, recalls, and regulatory information about products.</p>
    </div>
    """, unsafe_allow_html=True)

st.markdown("---")

# Navigation
st.subheader("🚀 Get Started")
st.info("👈 Use the sidebar to navigate between different features of the app!")

# Check for API keys
api_keys_configured = bool(os.getenv("GEMINI_API_KEY")) and bool(os.getenv("USDA_API_KEY"))

if not api_keys_configured:
    st.warning("""
    ⚠️ **API Keys Not Configured**
    
    To use all features of this app, please configure your API keys:
    1. Create a `.env` file in the project root
    2. Add your API keys:
       ```
       GEMINI_API_KEY=your_gemini_key
       USDA_API_KEY=your_usda_key
       ```
    3. Restart the app
    
    For deployment on Streamlit Cloud, add these as secrets in your dashboard.
    """)
else:
    st.success("✅ API keys configured successfully!")

# Quick stats
st.markdown("---")
st.subheader("📊 Features")

features = [
    ("🤖 AI-Powered Analysis", "Powered by Google Gemini for intelligent insights"),
    ("🌍 Global Database", "Access to OpenFoodFacts and USDA FoodData Central"),
    ("📱 Barcode Scanner", "Real-time barcode scanning with camera support"),
    ("🔔 Safety Alerts", "Real-time news and recall information"),
    ("📈 Trend Tracking", "Track your nutritional intake over time"),
    ("💬 Interactive Chat", "Ask questions about your food products")
]

cols = st.columns(2)
for idx, (feature, description) in enumerate(features):
    with cols[idx % 2]:
        st.markdown(f"**{feature}**")
        st.caption(description)

# Footer
st.markdown("---")
st.markdown("""
<div style="text-align: center; color: #666; padding: 2rem 0;">
    <p>Built with ❤️ using Streamlit | Powered by Google Gemini AI</p>
    <p>For support or feedback, please visit our GitHub repository</p>
</div>
""", unsafe_allow_html=True)
