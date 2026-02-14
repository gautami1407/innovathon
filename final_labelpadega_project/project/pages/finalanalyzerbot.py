import streamlit as st
from PIL import Image
import google.generativeai as genai
import io
import logging
from datetime import datetime
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import cv2
import numpy as np
from streamlit_webrtc import webrtc_streamer, WebRtcMode, RTCConfiguration
import av
import threading
import requests
import hashlib
import json
import os
import time
import feedparser
from bs4 import BeautifulSoup
from urllib.parse import quote_plus
from datetime import timedelta

class AppConfig:
    GEMINI_API_KEY = "AIzaSyByjZO5nUCwcFGvMp4oWSMOHRan_kYxUBY"  # Replace with your API key
    GEMINI_MODEL = "gemini-2.5-flash"
    SUPPORTED_IMAGE_TYPES = ["jpg", "jpeg", "png"]
    MAX_IMAGE_SIZE = (800, 800)
    
    # Barcode & News Config
    USDA_API_KEY = "NwTn1c91fQ0I0fKE9rBw0vP48cnesEUWE19hImjX"
    CACHE_DIR = os.path.join(os.path.expanduser("~"), ".product_analyzer_cache")
    ADDITIVES_CSV_PATH = r"C:\Users\DELL\Downloads\master_global_additives_regulatory_complete (1).csv"
    RTC_CONFIGURATION = RTCConfiguration({"iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]})
    
    FALLBACK_IMAGE = "https://images.unsplash.com/photo-1606787366850-de6330128bfc?w=800&q=80"
    
    SAFETY_KEYWORDS = [
        "recall", "recalled", "contamination", "contaminated", "banned", "unsafe",
        "warning", "alert", "fssai", "fda", "mislabel", "mislabeling",
        "mislabelled", "health risk", "bacteria", "salmonella", "listeria",
        "food poisoning", "violation", "failed test", "quality test"
    ]
    
    FOOD_CONTEXT_KEYWORDS = [
        "food", "noodles", "chocolate", "milk", "biscuit", "snack", "drink",
        "beverage", "product", "brand", "pack", "fssai", "fda", "factory",
        "consumer", "ingredient"
    ]

    # Enhanced configuration
    NUTRITION_THRESHOLDS = {
        "calories": {"low": 100, "medium": 300, "high": 500},
        "sugar": {"low": 5, "medium": 15, "high": 25},
        "protein": {"low": 5, "medium": 15, "high": 25},
        "sodium": {"low": 140, "medium": 400, "high": 700},  # Added sodium thresholds
        "saturated_fat": {"low": 2, "medium": 5, "high": 10},  # Added saturated fat thresholds
        "fiber": {"low": 2, "medium": 5, "high": 10},  # Added fiber thresholds
    }

    # Added food processing levels with descriptions
    PROCESSING_LEVELS = {
        "Unprocessed": "Natural foods with no processing",
        "Minimally processed": "Basic processes like washing, cutting, drying",
        "Processed": "Manufactured with salt, sugar, oil or other additives",
        "Highly processed": "Ultra-processed foods with numerous industrial ingredients"
    }

    # Added health impact scale
    HEALTH_IMPACT = {
        "Very Beneficial": "Substantial positive health effects",
        "Beneficial": "Moderate positive health effects",
        "Neutral": "Neither beneficial nor harmful",
        "Concerning": "Some potentially negative health effects",
        "Harmful": "Significant potentially negative health effects"
    }

# ============================================================
# NEWS & BARCODE HELPER FUNCTIONS
# ============================================================

def is_product_specific(entry, product_name):
    text = ""
    if hasattr(entry, "title"):
        text += entry.title.lower()
    if hasattr(entry, "summary"):
        text += entry.summary.lower()
    
    product_name = product_name.lower().strip()
    
    if product_name not in text:
        return False
    
    if not any(keyword in text for keyword in AppConfig.SAFETY_KEYWORDS):
        return False
        
    if not any(keyword in text for keyword in AppConfig.FOOD_CONTEXT_KEYWORDS):
        return False
        
    return True

def parse_article_date(entry):
    try:
        if entry.published_parsed:
            return datetime(*entry.published_parsed[:6])
    except:
        pass
    return None

def is_recent(entry, days=30):
    date = parse_article_date(entry)
    if not date:
        return True
    return date >= datetime.now() - timedelta(days=days)

def extract_thumbnail(entry):
    try:
        if hasattr(entry, "media_content"):
            return entry.media_content[0]["url"]
    except:
        pass
    try:
        if hasattr(entry, "media_thumbnail"):
            return entry.media_thumbnail[0]["url"]
    except:
        pass
    try:
        if hasattr(entry, "summary"):
            soup = BeautifulSoup(entry.summary, "html.parser")
            img = soup.find("img")
            if img:
                return img.get("src")
    except:
        pass
    return None

@st.cache_data(ttl=3600)
def extract_image_from_article(url):
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(url, headers=headers, timeout=5)
        soup = BeautifulSoup(r.text, "html.parser")
        og = soup.find("meta", property="og:image")
        if og and og.get("content"):
            return og["content"]
        twitter = soup.find("meta", attrs={"name": "twitter:image"})
        if twitter and twitter.get("content"):
            return twitter["content"]
    except:
        pass
    return None

def resolve_image(entry, link):
    img = extract_thumbnail(entry)
    if img and img.startswith("http"):
        return img
    img = extract_image_from_article(link)
    if img and img.startswith("http"):
        return img
    return AppConfig.FALLBACK_IMAGE

def fetch_product_news(product_name, max_articles=5):
    query = f'intitle:"{product_name}" ("recall" OR "contamination" OR "banned" OR "unsafe" OR "warning" OR "FSSAI" OR "FDA" OR "mislabel" OR "health risk")'
    rss_url = (
        "https://news.google.com/rss/search?"
        f"q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
    )
    feed = feedparser.parse(rss_url)
    articles = []
    seen = set()
    
    for entry in feed.entries:
        link = entry.link
        if link in seen: continue
        if not is_recent(entry): continue
        if not is_product_specific(entry, product_name): continue
        
        parts = entry.title.split(" - ")
        source = parts[-1] if len(parts) > 1 else "News"
        title = " - ".join(parts[:-1]) if len(parts) > 1 else entry.title
        
        article = {
            "title": title.strip(),
            "link": link.strip(),
            "source": source.strip(),
            "thumbnail": resolve_image(entry, link),
            "date": parse_article_date(entry)
        }
        articles.append(article)
        seen.add(link)
        if len(articles) >= max_articles: break
    return articles

def format_date(date):
    if not date: return "Recently"
    diff = datetime.now() - date
    if diff.days == 0: return "Today"
    if diff.days == 1: return "Yesterday"
    if diff.days < 7: return f"{diff.days} days ago"
    if diff.days < 30: return f"{diff.days // 7} weeks ago"
    return date.strftime("%b %d, %Y")

# ============================================================
# BARCODE SCANNER CLASSES
# ============================================================

class BarcodeScanner:
    def __init__(self):
        self.detector = cv2.barcode_BarcodeDetector()
        self.lock = threading.Lock()
        self.detected_barcode = None
    
    def process_frame(self, frame):
        img = frame.to_ndarray(format="bgr24")
        retval, decoded_info, decoded_type, points = self.detector.detectAndDecode(img)
        if retval and decoded_info:
            with self.lock:
                self.detected_barcode = decoded_info[0]
            if points is not None:
                points = points.astype(int)
                for i in range(len(points[0])):
                    pt1 = tuple(points[0][i])
                    pt2 = tuple(points[0][(i + 1) % len(points[0])])
                    cv2.line(img, pt1, pt2, (0, 255, 0), 3)
                cv2.putText(img, decoded_info[0], (50, 50), 
                           cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        return av.VideoFrame.from_ndarray(img, format="bgr24")
    
    def get_barcode(self):
        with self.lock:
            barcode = self.detected_barcode
            self.detected_barcode = None
            return barcode

class OpenFoodFactsFetcher:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': 'AIFoodAnalyzer/1.0'})
        self.base_url = "https://world.openfoodfacts.org/api/v0"
    
    def _get_cache_key(self, barcode):
        return hashlib.md5(f"off_{barcode}".encode()).hexdigest()
    
    def _load_cache(self, barcode):
        os.makedirs(AppConfig.CACHE_DIR, exist_ok=True)
        cache_file = os.path.join(AppConfig.CACHE_DIR, f"{self._get_cache_key(barcode)}.json")
        if os.path.exists(cache_file):
            try:
                with open(cache_file, 'r') as f:
                    data = json.load(f)
                if time.time() - data.get('timestamp', 0) < 86400:
                    return data.get('product')
            except:
                pass
        return None
    
    def _save_cache(self, barcode, product):
        os.makedirs(AppConfig.CACHE_DIR, exist_ok=True)
        cache_file = os.path.join(AppConfig.CACHE_DIR, f"{self._get_cache_key(barcode)}.json")
        try:
            with open(cache_file, 'w') as f:
                json.dump({'product': product, 'timestamp': time.time()}, f)
        except:
            pass
    
    @st.cache_data(ttl=86400)
    def fetch_product(_self, barcode):
        cached = _self._load_cache(barcode)
        if cached: return cached
        
        try:
            url = f"{_self.base_url}/product/{barcode}.json"
            response = _self.session.get(url, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            if data.get("status") == 1:
                product_data = data["product"]
                result = {
                    "barcode": barcode,
                    "name": product_data.get("product_name", "Unknown Product"),
                    "brand": product_data.get("brands", "Unknown Brand"),
                    "category": product_data.get("categories", "Unknown"),
                    "image": product_data.get("image_url"),
                    "ingredients": product_data.get("ingredients_text", "Not available"),
                    "ingredients_list": [i.get("text", "") for i in product_data.get("ingredients", [])],
                    "nutrients": product_data.get("nutriments", {}),
                    "nutri_score": product_data.get("nutrition_grades", "").upper(),
                    "nova_group": product_data.get("nova_group"),
                    "ecoscore": product_data.get("ecoscore_grade", "").upper(),
                    "allergens": [a.replace("en:", "").replace("-", " ").title() for a in product_data.get("allergens_tags", [])],
                    "additives": [a.replace("en:", "").upper() for a in product_data.get("additives_tags", [])],
                    "labels": product_data.get("labels", ""),
                    "packaging": product_data.get("packaging", ""),
                    "origin": product_data.get("countries", "Unknown")
                }
                _self._save_cache(barcode, result)
                return result
        except Exception as e:
            st.error(f"OpenFoodFacts Error: {str(e)}")
        return None
    
    @st.cache_data(ttl=86400)
    def search_by_name(_self, name):
        try:
            url = f"{_self.base_url}/../cgi/search.pl"
            params = {"search_terms": name, "json": 1, "page_size": 10}
            response = _self.session.get(url, params=params, timeout=10)
            data = response.json()
            return data.get("products", [])[:5]
        except:
            return []

class USDAFetcher:
    def __init__(self):
        self.session = requests.Session()
        self.base_url = "https://api.nal.usda.gov/fdc/v1"
    
    @st.cache_data(ttl=86400)
    def fetch_nutrition(_self, product_name):
        try:
            url = f"{_self.base_url}/foods/search"
            params = {
                "api_key": AppConfig.USDA_API_KEY,
                "query": product_name,
                "pageSize": 1
            }
            response = _self.session.get(url, params=params, timeout=10)
            data = response.json()
            
            if data.get("foods"):
                food = data["foods"][0]
                nutrients = {}
                for nutrient in food.get("foodNutrients", []):
                    name = nutrient.get("nutrientName", "")
                    value = nutrient.get("value", 0)
                    unit = nutrient.get("unitName", "")
                    if "Energy" in name and "KCAL" in unit.upper():
                        nutrients["energy-kcal_100g"] = value
                    elif "Protein" in name:
                        nutrients["proteins_100g"] = value
                    elif "Carbohydrate" in name:
                        nutrients["carbohydrates_100g"] = value
                    elif "Total lipid" in name or "Fat" in name:
                        nutrients["fat_100g"] = value
                    elif "Sugars" in name:
                        nutrients["sugars_100g"] = value
                    elif "Fiber" in name:
                        nutrients["fiber_100g"] = value
                    elif "Sodium" in name:
                        nutrients["salt_100g"] = value / 1000 * 2.5
                return nutrients
        except Exception as e:
            st.warning(f"USDA API unavailable: {str(e)}")
        return {}

class AdditiveAnalyzer:
    def __init__(self):
        self.additives_db = self._load_additives_database()
    
    def _load_additives_database(self):
        if os.path.exists(AppConfig.ADDITIVES_CSV_PATH):
            try:
                df = pd.read_csv(AppConfig.ADDITIVES_CSV_PATH)
                return df
            except:
                pass
        
        sample_data = {
            'additive_code': ['E102', 'E110', 'E120', 'E124', 'E127', 'E129', 'E951', 'E621', 'E320', 'E321'],
            'additive_name': ['Tartrazine', 'Sunset Yellow', 'Cochineal', 'Ponceau 4R', 'Erythrosine', 
                             'Allura Red', 'Aspartame', 'MSG', 'BHA', 'BHT'],
            'risk_level': ['High', 'High', 'Medium', 'High', 'High', 'High', 'Medium', 'Medium', 'High', 'High'],
            'banned_countries': [
                'Norway,Austria', 'Norway', 'USA', 'Norway,USA', 'USA', 'EU(restricted)', 
                'None', 'None', 'Japan', 'Japan,EU(restricted)'
            ],
            'health_effects': [
                'Hyperactivity,Allergies', 'Hyperactivity,Allergies', 'Allergic reactions',
                'Hyperactivity,Cancer concerns', 'Thyroid issues', 'Hyperactivity',
                'Headaches,Allergies', 'Headaches,Allergies', 'Carcinogen potential', 'Carcinogen potential'
            ]
        }
        return pd.DataFrame(sample_data)
    
    def analyze(self, additives_list):
        if not additives_list or self.additives_db is None:
            return []
        
        results = []
        for additive in additives_list:
            additive_clean = additive.strip().upper()
            match = self.additives_db[
                self.additives_db['additive_code'].str.upper() == additive_clean
            ]
            
            if not match.empty:
                row = match.iloc[0]
                results.append({
                    'code': row['additive_code'],
                    'name': row['additive_name'],
                    'risk_level': row['risk_level'],
                    'banned_countries': row['banned_countries'].split(',') if pd.notna(row['banned_countries']) else [],
                    'health_effects': row['health_effects'].split(',') if pd.notna(row['health_effects']) else []
                })
            else:
                results.append({
                    'code': additive_clean,
                    'name': 'Unknown',
                    'risk_level': 'Unknown',
                    'banned_countries': [],
                    'health_effects': []
                })
        return results

class HealthScorer:
    def calculate_score(self, nutrients):
        if not nutrients: return 50
        score = 100
        sugar = nutrients.get('sugars_100g', 0)
        if sugar > 15: score -= min(30, (sugar - 15) * 2)
        fat = nutrients.get('fat_100g', 0)
        if fat > 20: score -= min(20, (fat - 20) * 1.5)
        saturated_fat = nutrients.get('saturated-fat_100g', 0)
        if saturated_fat > 5: score -= min(15, (saturated_fat - 5) * 2)
        salt = nutrients.get('salt_100g', 0)
        if salt > 1.5: score -= min(20, (salt - 1.5) * 10)
        protein = nutrients.get('proteins_100g', 0)
        score += min(15, protein * 0.5)
        fiber = nutrients.get('fiber_100g', 0)
        score += min(10, fiber * 1.5)
        return max(0, min(100, score))
    
    def get_grade(self, score):
        if score >= 80: return "A", "#38a169"
        elif score >= 60: return "B", "#85bb2f"
        elif score >= 40: return "C", "#f59e0b"
        elif score >= 20: return "D", "#ee8100"
        else: return "E", "#e53e3e"



def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler('app.log')
        ]
    )
    return logging.getLogger(__name__)


class FoodLabelAnalyzerApp:
    def __init__(self):
        self.config = AppConfig()
        self.logger = setup_logging()
        self._configure_gemini()
        self._initialize_session_state()

    def _configure_gemini(self):
        try:
            genai.configure(api_key=self.config.GEMINI_API_KEY)
            self.logger.info("Gemini API configured successfully")
        except Exception as e:
            self.logger.error(f"Failed to configure Gemini API: {e}")
            st.error("Failed to initialize AI services. Please check your configuration.")
            st.stop()

    def _initialize_session_state(self):
        if 'chat_history' not in st.session_state:
            st.session_state.chat_history = []
        if 'analysis_results' not in st.session_state:
            st.session_state.analysis_results = None
        if 'analysis_data' not in st.session_state:
            st.session_state.analysis_data = {}
        if 'user_preferences' not in st.session_state:
            st.session_state.user_preferences = {
                'dietary': [],
                'allergies': [],
                'health_goals': [],
                'health_conditions': []  # Added health conditions preference
            }
        if 'last_analysis_time' not in st.session_state:
            st.session_state.last_analysis_time = None
        if 'question_response' not in st.session_state:
            st.session_state.question_response = ""
        if 'current_question' not in st.session_state:
            st.session_state.current_question = ""
        if 'trends' not in st.session_state:
            st.session_state.trends = []  # Add tracking for historical analyses
        if 'warnings' not in st.session_state:
            st.session_state.warnings = []  # Add warnings about food
        
        # Barcode & News State
        if 'product' not in st.session_state:
            st.session_state.product = None
        if 'history' not in st.session_state:
            st.session_state.history = []
        if 'scanned_barcode' not in st.session_state:
            st.session_state.scanned_barcode = None

    def render_sidebar(self):
        with st.sidebar:
            st.header("👤 User Preferences")

            # User profile
            with st.expander("📋 Profile Information", expanded=False):
                st.text_input("Name (optional)", key="user_name")
                st.selectbox("Age Group",
                             ["", "Child (<12)", "Teen (13-19)", "Adult (20-40)",
                              "Middle Age (41-65)", "Senior (65+)"])
                st.radio("Gender", ["", "Male", "Female", "Other"])
                st.number_input("Weight (kg)", min_value=0, max_value=300, step=1)
                st.number_input("Height (cm)", min_value=0, max_value=250, step=1)

            # Dietary Preferences
            st.subheader("🥗 Dietary Preferences")
            dietary = st.multiselect(
                "Select your diet:",
                ["Vegetarian", "Vegan", "Keto", "Paleo", "Gluten-free", "Dairy-free",
                 "Low Carb", "Low Fat", "Mediterranean", "DASH", "Pescatarian", "Flexitarian"],
                default=st.session_state.user_preferences['dietary']
            )

            # Allergies
            st.subheader("⚠ Allergies")
            allergies = st.multiselect(
                "Select allergies:",
                ["Nuts", "Peanuts", "Tree Nuts", "Dairy", "Lactose", "Gluten",
                 "Shellfish", "Eggs", "Soy", "Fish", "Wheat", "Sesame", "Sulfites"],
                default=st.session_state.user_preferences['allergies']
            )

            # Health Goals
            st.subheader("🎯 Health Goals")
            health_goals = st.multiselect(
                "Select your health goals:",
                ["Weight Loss", "Weight Maintenance", "Muscle Gain", "Heart Health",
                 "Blood Sugar Control", "Reduce Cholesterol", "Energy Boost",
                 "Better Sleep", "Gut Health", "Brain Health", "Hydration"],
                default=st.session_state.user_preferences['health_goals']
            )

            # Health Conditions
            st.subheader("🏥 Health Conditions")
            health_conditions = st.multiselect(
                "Select any health conditions:",
                ["Diabetes", "Hypertension", "Heart Disease", "Kidney Disease",
                 "GERD/Acid Reflux", "IBS", "Celiac Disease", "Inflammatory Conditions",
                 "Hypercholesterolemia", "Thyroid Issues"],
                default=st.session_state.user_preferences.get('health_conditions', [])
            )

            st.session_state.user_preferences = {
                'dietary': dietary,
                'allergies': allergies,
                'health_goals': health_goals,
                'health_conditions': health_conditions
            }

            # Export data option
            if st.button("Export My Data"):
                self._export_user_data()

    def _export_user_data(self):
        # Function to allow users to export their data and analysis history
        try:
            data = {
                "preferences": st.session_state.user_preferences,
                "analysis_history": st.session_state.trends
            }

            # Create CSV for download
            df = pd.DataFrame(st.session_state.trends)
            if not df.empty:
                csv = df.to_csv(index=False)
                st.download_button(
                    label="Download Analysis History",
                    data=csv,
                    file_name=f"food_analysis_history_{datetime.now().strftime('%Y%m%d')}.csv",
                    mime="text/csv"
                )
            else:
                st.info("No analysis history to export yet.")
        except Exception as e:
            self.logger.error(f"Export error: {e}")
            st.error("Failed to export data.")

    def analyze_food_image(self, image):
        try:
            img_byte_arr = io.BytesIO()
            image.save(img_byte_arr, format='JPEG')
            img_bytes = img_byte_arr.getvalue()

            model = genai.GenerativeModel(self.config.GEMINI_MODEL)

            # Enhanced prompt incorporating user preferences and structured output
            preferences = st.session_state.user_preferences
            prompt = (
                    "Analyze this food image and provide detailed information in the following JSON format structure. "
                    "The values should be as accurate as possible for numerical data, include units when appropriate. "
                    "Please structure your response like this (with your actual analysis values):\n\n"
                    "```json\n"
                    "{\n"
                    "  \"name\": \"Food Name\",\n"
                    "  \"nutrition\": {\n"
                    "    \"calories\": \"X kcal\",\n"
                    "    \"protein\": \"X g\",\n"
                    "    \"carbs\": \"X g\",\n"
                    "    \"sugars\": \"X g\",\n"
                    "    \"fats\": {\n"
                    "      \"total\": \"X g\",\n"
                    "      \"saturated\": \"X g\",\n"
                    "      \"trans\": \"X g\",\n"
                    "      \"unsaturated\": \"X g\"\n"
                    "    },\n"
                    "    \"fiber\": \"X g\",\n"
                    "    \"sodium\": \"X mg\",\n"
                    "    \"cholesterol\": \"X mg\",\n"
                    "    \"vitamins\": [\"list significant vitamins\"],\n"
                    "    \"minerals\": [\"list significant minerals\"]\n"
                    "  },\n"
                    "  \"ingredients\": [\"main ingredients\"],\n"
                    "  \"additives\": [\"food additives or E-numbers if present\"],\n"
                    "  \"allergens\": [\"potential allergens\"],\n"
                    "  \"servingSize\": \"X g/ml\",\n"
                    "  \"processingLevel\": \"one of: Unprocessed, Minimally processed, Processed, Highly processed\",\n"
                    "  \"nutritionalScore\": \"A to E (Nutri-Score rating if applicable)\",\n"
                    "  \"dietaryCompliance\": {\n"
                    f"    {', '.join([f'\"' + diet + '\": \"Compatible/Incompatible with reasons\"' for diet in preferences['dietary']])}" + (
                        ", " if preferences['dietary'] else "") + "\n"
                                                                  "    \"generalAssessment\": \"Overall dietary assessment\"\n"
                                                                  "  },\n"
                                                                  "  \"allergyRisks\": {\n"
                                                                  f"    {', '.join([f'\"' + allergy + '\": \"Safe/Unsafe with explanation\"' for allergy in preferences['allergies']])}" + (
                        ", " if preferences['allergies'] else "") + "\n"
                                                                    "    \"crossContamination\": \"Possible cross-contamination risks\"\n"
                                                                    "  },\n"
                                                                    "  \"healthImpact\": {\n"
                                                                    f"    {', '.join([f'\"' + goal + '\": \"Positive/Neutral/Negative with explanation\"' for goal in preferences['health_goals']])}" + (
                        ", " if preferences['health_goals'] else "") + "\n"
                                                                       f"    {', '.join([f'\"' + condition + '\": \"Safe/Caution/Avoid with explanation\"' for condition in preferences['health_conditions']])}" + (
                        ", " if preferences['health_conditions'] else "") + "\n"
                                                                            "    \"overallImpact\": \"Very Beneficial/Beneficial/Neutral/Concerning/Harmful\"\n"
                                                                            "  },\n"
                                                                            "  \"sustainability\": {\n"
                                                                            "    \"packaging\": \"Sustainability of packaging\",\n"
                                                                            "    \"carbonFootprint\": \"Estimated impact\",\n"
                                                                            "    \"waterUsage\": \"Estimated impact\"\n"
                                                                            "  },\n"
                                                                            "  \"storageAndPreparation\": {\n"
                                                                            "    \"storage\": \"Storage recommendations\",\n"
                                                                            "    \"shelfLife\": \"Expected shelf life\",\n"
                                                                            "    \"preparation\": \"Preparation suggestions\"\n"
                                                                            "  },\n"
                                                                            "  \"warnings\": [\"list any important warnings\"],\n"
                                                                            "  \"recommendations\": [\"personalized recommendations\"]\n"
                                                                            "}\n"
                                                                            "```\n\n"
                                                                            "If you cannot determine an exact value for any field, provide your best estimate and indicate this."
                                                                            "Focus on accuracy rather than completeness if information is limited."
            )

            response = model.generate_content([prompt, {"mime_type": "image/jpeg", "data": img_bytes}])

            if response and hasattr(response, 'text'):
                try:
                    # Extract JSON data (looking for JSON within ```json ``` blocks if present)
                    analysis_text = response.text
                    import json
                    import re

                    # Try to find JSON block
                    json_match = re.search(r'```json\s*(.*?)\s*```', analysis_text, re.DOTALL)
                    if json_match:
                        json_str = json_match.group(1)
                    else:
                        # If no JSON code block found, assume the entire response might be JSON
                        json_str = analysis_text

                    # Clean up the string by removing any non-JSON elements
                    cleaned_json_str = re.sub(r'[^\{\}\[\]",:0-9a-zA-Z\s._-]', '', json_str)
                    analysis_data = json.loads(cleaned_json_str)

                    # Store structured data
                    st.session_state.analysis_data = analysis_data

                    # Store full text
                    st.session_state.analysis_results = analysis_text

                    # Create markdown for display
                    markdown_result = self._create_markdown_from_json(analysis_data)

                    # Add to trends
                    self._add_to_trends(analysis_data)

                    # Extract warnings
                    if "warnings" in analysis_data and analysis_data["warnings"]:
                        st.session_state.warnings = analysis_data["warnings"]

                    st.session_state.last_analysis_time = datetime.now()
                    return markdown_result
                except json.JSONDecodeError as e:
                    self.logger.error(f"JSON parsing error: {e}")
                    # Fallback to text display if JSON parsing fails
                    st.session_state.analysis_results = analysis_text
                    st.session_state.last_analysis_time = datetime.now()
                    return analysis_text
            return "No analysis result."

        except Exception as e:
            self.logger.error(f"Image analysis error: {e}")
            return "Error analyzing image."

    def _create_markdown_from_json(self, data):
        """Convert the structured analysis data to a formatted markdown display"""
        try:
            md = f"# {data.get('name', 'Food Analysis Results')}\n\n"

            # Create nutritional table
            md += "## 📊 Nutritional Information\n\n"
            md += "| Nutrient | Amount | % Daily Value* |\n"
            md += "|----------|--------|---------------|\n"

            nutrition = data.get('nutrition', {})
            md += f"| Calories | {nutrition.get('calories', 'N/A')} | |\n"
            md += f"| Protein | {nutrition.get('protein', 'N/A')} | |\n"
            md += f"| Carbohydrates | {nutrition.get('carbs', 'N/A')} | |\n"
            md += f"| Sugars | {nutrition.get('sugars', 'N/A')} | |\n"

            fats = nutrition.get('fats', {})
            md += f"| Total Fat | {fats.get('total', 'N/A')} | |\n"
            md += f"| Saturated Fat | {fats.get('saturated', 'N/A')} | |\n"
            md += f"| Trans Fat | {fats.get('trans', 'N/A')} | |\n"
            md += f"| Unsaturated Fat | {fats.get('unsaturated', 'N/A')} | |\n"

            md += f"| Fiber | {nutrition.get('fiber', 'N/A')} | |\n"
            md += f"| Sodium | {nutrition.get('sodium', 'N/A')} | |\n"
            md += f"| Cholesterol | {nutrition.get('cholesterol', 'N/A')} | |\n"
            md += "\n*Percent Daily Values based on a 2,000 calorie diet\n\n"

            # Ingredients and additives
            md += "## 🍲 Ingredients & Additives\n\n"
            ingredients = data.get('ingredients', [])
            if ingredients:
                md += "### Ingredients\n"
                for ingredient in ingredients:
                    md += f"- {ingredient}\n"
                md += "\n"

            additives = data.get('additives', [])
            if additives:
                md += "### Additives\n"
                for additive in additives:
                    md += f"- {additive}\n"
                md += "\n"

            # Allergen information
            md += "## ⚠️ Allergen Information\n\n"
            allergens = data.get('allergens', [])
            if allergens:
                md += "### Identified Allergens\n"
                for allergen in allergens:
                    md += f"- {allergen}\n"
                md += "\n"

            allergy_risks = data.get('allergyRisks', {})
            if allergy_risks:
                md += "### Allergy Assessment\n"
                md += "| Allergen | Status | Notes |\n"
                md += "|----------|--------|-------|\n"
                for allergen, status in allergy_risks.items():
                    if allergen != "crossContamination":
                        md += f"| {allergen} | {status} |\n"
                if "crossContamination" in allergy_risks:
                    md += f"\n**Cross-contamination risk**: {allergy_risks['crossContamination']}\n\n"

            # Dietary compliance
            md += "## 🥗 Dietary Compliance\n\n"
            dietary = data.get('dietaryCompliance', {})
            if dietary:
                md += "| Diet | Compatibility | \n"
                md += "|------|---------------|\n"
                for diet, compliance in dietary.items():
                    if diet != "generalAssessment":
                        md += f"| {diet} | {compliance} |\n"
                if "generalAssessment" in dietary:
                    md += f"\n**Overall assessment**: {dietary['generalAssessment']}\n\n"

            # Health impact
            md += "## 💚 Health Impact\n\n"
            health = data.get('healthImpact', {})
            if health:
                if "overallImpact" in health:
                    overall = health["overallImpact"]
                    color = {
                        "Very Beneficial": "🟢",
                        "Beneficial": "🟢",
                        "Neutral": "🟡",
                        "Concerning": "🟠",
                        "Harmful": "🔴"
                    }.get(overall, "⚪")
                    md += f"**Overall health impact**: {color} {overall}\n\n"

                md += "| Health Factor | Impact |\n"
                md += "|--------------|--------|\n"
                for factor, impact in health.items():
                    if factor not in ["overallImpact"]:
                        md += f"| {factor} | {impact} |\n"
                md += "\n"

            # Serving and processing
            md += "## ℹ️ Additional Information\n\n"
            md += f"**Serving size**: {data.get('servingSize', 'Not specified')}\n"
            md += f"**Processing level**: {data.get('processingLevel', 'Not specified')}\n"
            md += f"**Nutritional score**: {data.get('nutritionalScore', 'Not available')}\n\n"

            # Storage and preparation
            storage = data.get('storageAndPreparation', {})
            if storage:
                md += "### Storage & Preparation\n"
                md += f"- **Storage**: {storage.get('storage', 'Not specified')}\n"
                md += f"- **Shelf life**: {storage.get('shelfLife', 'Not specified')}\n"
                md += f"- **Preparation**: {storage.get('preparation', 'Not specified')}\n\n"

            # Sustainability
            sustainability = data.get('sustainability', {})
            if sustainability:
                md += "### Sustainability\n"
                md += f"- **Packaging**: {sustainability.get('packaging', 'Not evaluated')}\n"
                md += f"- **Carbon footprint**: {sustainability.get('carbonFootprint', 'Not evaluated')}\n"
                md += f"- **Water usage**: {sustainability.get('waterUsage', 'Not evaluated')}\n\n"

            # Warnings (highlighted)
            warnings = data.get('warnings', [])
            if warnings:
                md += "## ⛔ Important Warnings\n\n"
                for warning in warnings:
                    md += f"- ⚠️ **{warning}**\n"
                md += "\n"

            # Recommendations
            recommendations = data.get('recommendations', [])
            if recommendations:
                md += "## 💡 Personalized Recommendations\n\n"
                for rec in recommendations:
                    md += f"- {rec}\n"

            return md

        except Exception as e:
            self.logger.error(f"Markdown creation error: {e}")
            return "Error formatting analysis results."

    def _add_to_trends(self, analysis_data):
        """Add the current analysis to the user's trends history"""
        try:
            if not analysis_data:
                return

            # Extract key metrics for trending
            trend_item = {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "food": analysis_data.get("name", "Unknown"),
                "calories": self._extract_numeric_value(analysis_data.get("nutrition", {}).get("calories", "0")),
                "protein": self._extract_numeric_value(analysis_data.get("nutrition", {}).get("protein", "0")),
                "carbs": self._extract_numeric_value(analysis_data.get("nutrition", {}).get("carbs", "0")),
                "fat": self._extract_numeric_value(
                    analysis_data.get("nutrition", {}).get("fats", {}).get("total", "0")),
                "processing_level": analysis_data.get("processingLevel", "Unknown"),
                "health_impact": analysis_data.get("healthImpact", {}).get("overallImpact", "Unknown")
            }

            st.session_state.trends.append(trend_item)

            # Keep only the last 20 items
            if len(st.session_state.trends) > 20:
                st.session_state.trends = st.session_state.trends[-20:]

        except Exception as e:
            self.logger.error(f"Trend tracking error: {e}")

    def _extract_numeric_value(self, value_str):
        """Extract numeric value from strings like '150 kcal' or '20 g'"""
        try:
            import re
            match = re.search(r'(\d+\.?\d*)', str(value_str))
            if match:
                return float(match.group(1))
            return 0
        except:
            return 0

    def render_analysis_section(self):
        st.header("📸 Food Image Analysis")

        col1, col2 = st.columns([2, 1])

        with col1:
            uploaded_file = st.file_uploader(
                "Upload food image for analysis",
                type=self.config.SUPPORTED_IMAGE_TYPES,
                help="Upload a clear image of your food item or its label"
            )

            if uploaded_file:
                image = Image.open(uploaded_file)
                st.image(image, caption="Uploaded Food Image", use_column_width=True)

                if st.button("🔍 Analyze Food", type="primary"):
                    with st.spinner("Analyzing your food..."):
                        analysis_result = self.analyze_food_image(image)
                        st.success("Analysis Complete!")

                        # Show immediate warnings if any
                        if st.session_state.warnings:
                            with st.expander("⚠️ IMPORTANT WARNINGS", expanded=True):
                                for warning in st.session_state.warnings:
                                    st.warning(warning)

                        # Display analysis table
                        st.markdown(analysis_result)

        with col2:
            if st.session_state.last_analysis_time:
                st.info(f"Last analysis: {st.session_state.last_analysis_time.strftime('%Y-%m-%d %H:%M:%S')}")

            if st.session_state.analysis_data:
                # Quick summary card
                with st.container():
                    st.subheader("🔔 Quick Summary")

                    # Get data for summary
                    name = st.session_state.analysis_data.get('name', 'This food')
                    health_impact = st.session_state.analysis_data.get('healthImpact', {}).get('overallImpact',
                                                                                               'Neutral')
                    processing = st.session_state.analysis_data.get('processingLevel', 'Unknown')

                    # Health impact color coding
                    impact_color = {
                        "Very Beneficial": "green",
                        "Beneficial": "green",
                        "Neutral": "gray",
                        "Concerning": "orange",
                        "Harmful": "red"
                    }.get(health_impact, "gray")

                    # Display summary
                    st.markdown(f"**Food:** {name}")
                    st.markdown(f"**Health Impact:** :{impact_color}[{health_impact}]")
                    st.markdown(f"**Processing Level:** {processing}")

                    # Display allergen warnings if applicable
                    user_allergies = st.session_state.user_preferences.get('allergies', [])
                    if user_allergies:
                        food_allergens = st.session_state.analysis_data.get('allergens', [])
                        matching_allergens = [a for a in user_allergies if
                                              any(a.lower() in allergen.lower() for allergen in food_allergens)]

                        if matching_allergens:
                            st.error(f"⚠️ Contains allergens you're sensitive to: {', '.join(matching_allergens)}")

                # Health score visualization
                health_scores = {}
                health_impact = st.session_state.analysis_data.get('healthImpact', {})
                for goal in st.session_state.user_preferences.get('health_goals', []):
                    if goal in health_impact:
                        impact = health_impact[goal]
                        if "Positive" in impact or "Beneficial" in impact:
                            health_scores[goal] = 5
                        elif "Neutral" in impact:
                            health_scores[goal] = 3
                        else:
                            health_scores[goal] = 1

                if health_scores:
                    score_df = pd.DataFrame({"Goal": list(health_scores.keys()), "Score": list(health_scores.values())})
                    fig = px.bar(score_df, x="Score", y="Goal", orientation='h',
                                 color="Score", color_continuous_scale=["red", "yellow", "green"],
                                 title="Alignment with Your Health Goals",
                                 range_color=[1, 5])
                    st.plotly_chart(fig, use_container_width=True)

            # Show relevant questions based on analysis
            if st.session_state.analysis_results:
                self.render_follow_up_questions()

                # Add chat interface directly on analysis page
                self.render_inline_chat()

    def render_trends_section(self):
        st.header("📈 Your Food Trends")

        if not st.session_state.trends:
            st.info("No food analysis history yet. Start by analyzing a food image!")
            return

        # Display recent food items analyzed
        st.subheader("Recent Foods Analyzed")
        trends_df = pd.DataFrame(st.session_state.trends)
        st.dataframe(trends_df[["timestamp", "food", "calories", "protein", "carbs", "fat", "processing_level"]])

        # Calories trend over time
        st.subheader("Caloric Intake Trend")
        fig = px.line(trends_df, x="timestamp", y="calories", markers=True,
                      title="Calories per Food Item")
        st.plotly_chart(fig, use_container_width=True)

        # Processing level distribution
        st.subheader("Processing Level Distribution")
        processing_counts = trends_df["processing_level"].value_counts().reset_index()
        processing_counts.columns = ["Processing Level", "Count"]
        fig = px.pie(processing_counts, values="Count", names="Processing Level",
                     title="Distribution of Processing Levels in Your Diet")
        st.plotly_chart(fig, use_container_width=True)

        # Macronutrient breakdown
        st.subheader("Average Macronutrient Distribution")
        macros_df = pd.DataFrame({
            "Nutrient": ["Protein", "Carbs", "Fat"],
            "Grams": [
                trends_df["protein"].mean(),
                trends_df["carbs"].mean(),
                trends_df["fat"].mean()
            ]
        })
        fig = px.bar(macros_df, x="Nutrient", y="Grams", title="Average Macronutrient Content")
        st.plotly_chart(fig, use_container_width=True)

        # Food health impact distribution
        st.subheader("Health Impact Distribution")
        impact_counts = trends_df["health_impact"].value_counts().reset_index()
        impact_counts.columns = ["Health Impact", "Count"]
        fig = px.bar(impact_counts, x="Health Impact", y="Count",
                     color="Health Impact",
                     color_discrete_map={
                         "Very Beneficial": "green",
                         "Beneficial": "lightgreen",
                         "Neutral": "gray",
                         "Concerning": "orange",
                         "Harmful": "red"
                     },
                     title="Distribution of Food Health Impact")
        st.plotly_chart(fig, use_container_width=True)

    def render_follow_up_questions(self):
        if st.session_state.analysis_results:
            st.subheader("❓ Ask More About Your Food")

            # Enhanced questions based on food type and user preferences
            questions = {
                "nutrition": "Tell me more about the nutritional value",
                "allergies": "Is this safe for my allergies?",
                "diet": "Does this fit my diet?",
                "health": "How does this align with my health goals?",
                "alternatives": "What are healthier alternatives?",
                "preparation": "How should I prepare this food?",
                "compare": "How does this compare to similar foods?",
                "science": "What's the science behind this food?",
                "portion": "What's an appropriate portion size?",
                "meal": "What can I pair this with for a balanced meal?"
            }

            # Create two rows of buttons with improved layout
            rows = [st.columns(3) for _ in range(4)]  # 4 rows of 3 buttons
            buttons = [col for row in rows for col in row]  # Flatten the list

            response_container = st.container()

            # Create buttons with improved styling
            for i, (key, question) in enumerate(questions.items()):
                if i < len(buttons):
                    with buttons[i]:
                        if st.button(question, key=f"btn_{key}", use_container_width=True):
                            with st.spinner("Generating response..."):
                                st.session_state.current_question = question
                                st.session_state.question_response = self.get_specific_analysis(question)

                                # Add to chat history for context
                                st.session_state.chat_history.append({"role": "user", "content": question})
                                st.session_state.chat_history.append(
                                    {"role": "assistant", "content": st.session_state.question_response})

            # Display response
            with response_container:
                if st.session_state.question_response:
                    st.subheader(f"Response: {st.session_state.current_question}")
                    st.markdown(st.session_state.question_response)

    def render_inline_chat(self):
        st.subheader("💬 Chat about your food")

        # Display recent chat history (last 4 messages)
        if st.session_state.chat_history:
            with st.expander("Recent conversation:", expanded=True):
                for message in st.session_state.chat_history[-4:]:
                    with st.chat_message(message["role"]):
                        st.markdown(message["content"])

        # Chat input with suggestions
        col1, col2 = st.columns([4, 1])
        with col1:
            # Adjusted to remove placeholder if necessary
            prompt = st.chat_input("Ask about your food...")  # Remove placeholder if not supported
        with col2:
            send_button = st.button("Send", key="send_chat", use_container_width=True)

        # Quick suggestion chips
        st.markdown("**Quick questions:**")
        suggestion_cols = st.columns(4)
        suggestions = [
            "Is this processed?",
            "Nutritional benefits?",
            "Good for weight loss?",
            "Any side effects?"
        ]

        for i, suggestion in enumerate(suggestions):
            with suggestion_cols[i]:
                if st.button(suggestion, key=f"suggestion_{i}"):
                    prompt = suggestion
                    send_button = True

        if send_button and prompt:
            st.session_state.chat_history.append({"role": "user", "content": prompt})

            with st.spinner("Generating response..."):
                response = self.get_ai_response(prompt)
                st.session_state.chat_history.append({"role": "assistant", "content": response})

            # Force a rerun to show the updated chat
            st.rerun()

    def render_chat_interface(self):
        st.header("💬 Full Chat History")

        # Display chat history
        if not st.session_state.chat_history:
            st.info("No chat history yet. Start a conversation on the Analysis tab!")
        else:
            for message in st.session_state.chat_history:
                with st.chat_message(message["role"]):
                    st.markdown(message["content"])

        # Chat input with a unique key
        if prompt := st.chat_input("Ask about your food...", key="chat_input"):  # Added a unique key
            st.session_state.chat_history.append({"role": "user", "content": prompt})

            with st.chat_message("user"):
                st.markdown(prompt)

            with st.chat_message("assistant"):
                response = self.get_ai_response(prompt)
                st.markdown(response)
                st.session_state.chat_history.append({"role": "assistant", "content": response})

    def render_education_section(self):
        """New section for educational content about nutrition and food labels"""
        st.header("📚 Learn About Nutrition & Food Labels")

        # Educational tabs
        tab1, tab2, tab3, tab4 = st.tabs([
            "Reading Food Labels",
            "Nutrition Basics",
            "Food Additives",
            "Health Claims"
        ])

        with tab1:
            st.subheader("How to Read Food Labels")
            st.markdown("""
            ### Understanding Nutrition Facts Panels

            Food labels provide crucial information about what you're eating. Here's how to decode them:

            1. **Serving Size**: All nutritional information is based on this amount
            2. **Calories**: Energy provided by one serving
            3. **% Daily Value**: Shows how much a nutrient contributes to a 2,000 calorie daily diet
            4. **Macronutrients**: Fat, carbohydrates, and protein
            5. **Vitamins and Minerals**: Essential micronutrients

            ### Key Areas to Check

            - **Ingredient List**: Ingredients are listed in descending order by weight
            - **Allergen Information**: Required to be clearly stated
            - **Health Claims**: Regulated statements about health benefits

            ### Red Flags on Labels

            - Long ingredient lists with chemical names
            - High amounts of added sugars (look for names ending in "-ose")
            - High sodium content (over 20% DV per serving)
            - Partially hydrogenated oils (trans fats)
            """)

            st.image("https://www.fda.gov/files/styles/main_image_medium/public/NFLS-v5-sample.png",
                     caption="Sample Nutrition Facts Label (FDA)", use_column_width=True)

        with tab2:
            st.subheader("Nutrition Basics")
            st.markdown("""
            ### Macronutrients

            - **Proteins**: Building blocks for muscles and tissues (4 calories/gram)
            - **Carbohydrates**: Primary energy source (4 calories/gram)
            - **Fats**: Essential for hormone production and nutrient absorption (9 calories/gram)

            ### Micronutrients

            - **Vitamins**: Organic compounds needed in small amounts
            - **Minerals**: Inorganic elements needed for various bodily functions

            ### Understanding Processed Foods

            The NOVA classification system categorizes foods by processing level:

            1. **Unprocessed/Minimally Processed**: Whole foods, minimal changes
            2. **Processed Culinary Ingredients**: Oils, flours, sugars
            3. **Processed Foods**: Canned vegetables, cheese, bread
            4. **Ultra-Processed Foods**: Industrial formulations with many ingredients
            """)

            # Food processing chart
            processing_data = {
                "Category": ["Unprocessed", "Minimally Processed", "Processed", "Ultra-Processed"],
                "Health Impact": [5, 4, 3, 1],
                "Examples": [
                    "Fresh fruits, vegetables, eggs",
                    "Frozen vegetables, roasted nuts",
                    "Canned foods, cheese, bread",
                    "Chips, soda, frozen meals"
                ]
            }
            processing_df = pd.DataFrame(processing_data)
            st.dataframe(processing_df, use_container_width=True)

        with tab3:
            st.subheader("Common Food Additives")
            st.markdown("""
            ### Understanding E-Numbers and Additives

            Food additives serve various purposes from preservation to enhancing flavor or appearance.

            ### Common Additive Categories:

            - **Colors (E100-E199)**: Add or restore color
            - **Preservatives (E200-E299)**: Prevent spoilage
            - **Antioxidants (E300-E399)**: Prevent oxidation/rancidity
            - **Thickeners/Stabilizers (E400-E499)**: Modify texture
            - **Emulsifiers (E500-E599)**: Help mix ingredients that normally separate

            ### Controversial Additives

            Some additives have sparked health concerns:

            - **Artificial Colors (E102, E104, E110)**: Linked to hyperactivity in children
            - **BHA/BHT (E320, E321)**: Possible endocrine disruptors
            - **MSG (E621)**: May cause sensitivity reactions in some individuals
            - **Sodium Nitrite (E250)**: Forms potentially carcinogenic compounds

            ### Natural vs. Artificial

            "Natural" doesn't always mean healthier. Evaluate additives based on:

            1. Purpose in the food
            2. Research on safety
            3. Your individual sensitivities
            """)

            # Additives table
            st.markdown("#### Common Food Additives and Their Functions")
            additives_data = {
                "Additive": ["Citric Acid (E330)", "Lecithin (E322)", "Xanthan Gum (E415)", "Ascorbic Acid (E300)",
                             "Sodium Benzoate (E211)"],
                "Function": ["Acidifier, preservative", "Emulsifier", "Thickener, stabilizer", "Antioxidant",
                             "Preservative"],
                "Common In": ["Soft drinks, jams", "Chocolate, margarine", "Sauces, dressings", "Fruit products",
                              "Acidic foods, soft drinks"],
                "Origin": ["Natural/Synthetic", "Natural", "Natural (fermented)", "Natural/Synthetic", "Synthetic"]
            }
            additives_df = pd.DataFrame(additives_data)
            st.dataframe(additives_df, use_container_width=True)

        with tab4:
            st.subheader("Understanding Health Claims")
            st.markdown("""
            ### Regulated Health Claims

            Food packages often display claims about health benefits. These are regulated but can be misleading:

            ### Types of Claims:

            1. **Nutrient Content Claims**: "Low fat," "High in fiber"
            2. **Health Claims**: Link a food to reduced disease risk
            3. **Structure/Function Claims**: Describe how a nutrient affects body structure/function

            ### Common Misleading Terms:

            - **"Natural"**: No clear definition; doesn't mean unprocessed or healthy
            - **"Made with whole grains"**: May contain minimal whole grains
            - **"No added sugar"**: May still be high in natural sugars
            - **"Low-fat"**: Often has added sugar to compensate for taste
            - **"Organic"**: Refers to production methods, not nutritional quality

            ### How to Evaluate Claims:

            - Check the ingredients list
            - Review the nutrition facts panel
            - Look beyond front-of-package marketing
            - Consider the whole food in context of your diet
            """)

            # Health claims vs reality
            st.markdown("#### Common Claims vs. Reality")
            claims_data = {
                "Claim": ["Low Fat", "All Natural", "Made with Whole Grains", "No Added Sugar", "Organic"],
                "What it Means": ["Less than 3g fat per serving", "No standard definition",
                                  "Contains some whole grains", "No sugar added during processing",
                                  "Meets USDA organic standards"],
                "Reality Check": ["May be high in sugar", "Can include processed ingredients",
                                  "May be mostly refined flour", "May be naturally high in sugar",
                                  "Not necessarily more nutritious"]
            }
            claims_df = pd.DataFrame(claims_data)
            st.dataframe(claims_df, use_container_width=True)

    def get_specific_analysis(self, question):
        try:
            model = genai.GenerativeModel(self.config.GEMINI_MODEL)

            # Create context-aware prompt with structured data
            analysis_json = st.session_state.analysis_data
            prompt = (
                f"Based on the previous food analysis data:\n{str(analysis_json)}\n\n"
                f"And considering user preferences:\n"
                f"Dietary: {st.session_state.user_preferences['dietary']}\n"
                f"Allergies: {st.session_state.user_preferences['allergies']}\n"
                f"Health Goals: {st.session_state.user_preferences['health_goals']}\n"
                f"Health Conditions: {st.session_state.user_preferences['health_conditions']}\n\n"
                f"Please answer this question: {question}\n"
                "Provide a detailed but concise response with actionable information."
                "Format your response using markdown for readability."
            )

            response = model.generate_content(prompt)
            return response.text if response and hasattr(response, 'text') else "Unable to generate response."

        except Exception as e:
            self.logger.error(f"Question analysis error: {e}")
            return "Error generating response."

    def get_ai_response(self, user_query):
        try:
            model = genai.GenerativeModel(self.config.GEMINI_MODEL)

            # Create context-aware prompt for chat with more detailed structure
            analysis_json = st.session_state.analysis_data

            # Include chat history for context
            chat_history_text = ""
            if st.session_state.chat_history:
                recent_messages = st.session_state.chat_history[-6:]  # Include 6 most recent messages for context
                for msg in recent_messages:
                    chat_history_text += f"{msg['role'].upper()}: {msg['content']}\n"

            context = (
                f"CONTEXT:\n"
                f"User Preferences:\n"
                f"- Diet: {', '.join(st.session_state.user_preferences['dietary']) if st.session_state.user_preferences['dietary'] else 'None specified'}\n"
                f"- Allergies: {', '.join(st.session_state.user_preferences['allergies']) if st.session_state.user_preferences['allergies'] else 'None specified'}\n"
                f"- Health Goals: {', '.join(st.session_state.user_preferences['health_goals']) if st.session_state.user_preferences['health_goals'] else 'None specified'}\n"
                f"- Health Conditions: {', '.join(st.session_state.user_preferences['health_conditions']) if st.session_state.user_preferences['health_conditions'] else 'None specified'}\n"
                f"\nAnalyzed Food Data: {str(analysis_json) if analysis_json else 'No food currently analyzed'}\n"
                f"\nRecent Conversation:\n{chat_history_text}\n"
                f"\nCURRENT USER QUESTION: {user_query}\n\n"
                f"Instructions:\n"
                f"1. Answer the user's question specifically about the food.\n"
                f"2. If the question is unrelated to food analysis, nutrition, or health, politely redirect to food topics.\n"
                f"3. Format your response with markdown for clarity.\n"
                f"4. Keep responses concise but informative.\n"
                f"5. Include specific numbers and facts when available.\n"
                f"6. If appropriate, add a brief research citation or evidence for claims made."
            )

            response = model.generate_content(context)
            return response.text if response and hasattr(response, 'text') else "I couldn't generate a response."

        except Exception as e:
            self.logger.error(f"Chat response error: {e}")
            return "I encountered an error while processing your question."

    def render_report_section(self):
        """New section for generating comprehensive health reports"""
        st.header("📊 Generate Nutrition Report")

        if not st.session_state.analysis_data:
            st.warning("Please analyze a food item first to generate a report.")
            return

        col1, col2 = st.columns([1, 1])

        with col1:
            st.subheader("Report Options")

            report_type = st.selectbox(
                "Report Type",
                ["Basic Nutritional Analysis", "Comprehensive Health Assessment",
                 "Diet Compatibility Check", "Allergen Safety Report"]
            )

            include_recommendations = st.checkbox("Include Personalized Recommendations", value=True)
            include_alternatives = st.checkbox("Include Healthier Alternatives", value=True)
            include_scientific_evidence = st.checkbox("Include Scientific References", value=False)

            if st.button("Generate Report", type="primary"):
                with st.spinner("Generating your custom nutrition report..."):
                    report = self.generate_custom_report(
                        report_type,
                        include_recommendations,
                        include_alternatives,
                        include_scientific_evidence
                    )

                    # Store report for download
                    st.session_state.current_report = report

        with col2:
            st.subheader("Previous Reports")
            st.info("Your recent reports will appear here")

        # Display current report if available
        if hasattr(st.session_state, 'current_report') and st.session_state.current_report:
            st.subheader("Your Generated Report")
            st.markdown(st.session_state.current_report)

            # Provide download option
            report_text = st.session_state.current_report
            st.download_button(
                label="Download Report as PDF",
                data=report_text,
                file_name=f"nutrition_report_{datetime.now().strftime('%Y%m%d')}.txt",
                mime="text/plain"
            )

    def generate_custom_report(self, report_type, include_recommendations, include_alternatives,
                               include_scientific_evidence):
        """Generate a custom report based on user preferences"""
        try:
            model = genai.GenerativeModel(self.config.GEMINI_MODEL)

            # Get data for report
            analysis_data = st.session_state.analysis_data
            user_prefs = st.session_state.user_preferences

            # Create prompt for report generation
            prompt = (
                f"Generate a {report_type} for the food: {analysis_data.get('name', 'analyzed food')}.\n\n"
                f"Food analysis data:\n{str(analysis_data)}\n\n"
                f"User profile:\n"
                f"- Dietary preferences: {user_prefs['dietary']}\n"
                f"- Allergies: {user_prefs['allergies']}\n"
                f"- Health goals: {user_prefs['health_goals']}\n"
                f"- Health conditions: {user_prefs['health_conditions']}\n\n"
                f"Include personalized recommendations: {include_recommendations}\n"
                f"Include healthier alternatives: {include_alternatives}\n"
                f"Include scientific evidence: {include_scientific_evidence}\n\n"
                f"Format the report using detailed markdown with proper headers, sections, and formatting.\n"
                f"Create a well-structured, professional-looking report with clear sections and visual hierarchy.\n"
                f"Include a summary at the beginning and a conclusion at the end.\n"
            )

            response = model.generate_content(prompt)
            if response and hasattr(response, 'text'):
                return response.text
            return "Failed to generate report."

        except Exception as e:
            self.logger.error(f"Report generation error: {e}")
            return "Error generating nutrition report."

    def render_barcode_section(self):
        st.header("🔍 Scan Product Code")
        
        # Initialize fetchers
        off_fetcher = OpenFoodFactsFetcher()
        usda_fetcher = USDAFetcher()
        additive_analyzer = AdditiveAnalyzer()
        health_scorer = HealthScorer()
        
        tab1, tab2 = st.tabs(["📷 Camera Scanner", "🔎 Manual Search"])
        
        with tab1:
            st.markdown("### Real-Time Barcode Scanner")
            st.markdown("Position barcode in front of camera")
            
            # Camera Scanner logic
            scanner = BarcodeScanner()
            class VideoProcessor:
                def recv(self, frame):
                    return scanner.process_frame(frame)
            
            ctx = webrtc_streamer(
                key="barcode_scanner",
                mode=WebRtcMode.SENDRECV,
                rtc_configuration=AppConfig.RTC_CONFIGURATION,
                video_processor_factory=VideoProcessor,
                media_stream_constraints={"video": True, "audio": False},
                async_processing=True,
            )
            
            detected = scanner.get_barcode()
            if detected:
                st.session_state.scanned_barcode = detected
                st.success(f"✅ Detected: {detected}")
                st.rerun()
            
            if st.session_state.scanned_barcode:
                barcode = st.session_state.scanned_barcode
                st.session_state.scanned_barcode = None
                
                with st.spinner(f"Fetching product data for {barcode}..."):
                    product = off_fetcher.fetch_product(barcode)
                    if product:
                        if not product.get('nutrients') or len(product.get('nutrients', {})) < 3:
                            usda_nutrients = usda_fetcher.fetch_nutrition(product.get('name', ''))
                            if usda_nutrients:
                                product['nutrients'].update(usda_nutrients)
                        
                        st.session_state.product = product
                        if product not in st.session_state.history:
                            st.session_state.history.insert(0, product)
                        st.rerun()
                    else:
                        st.error("Product not found in database")

        with tab2:
            col1, col2 = st.columns([4, 1])
            with col1:
                search_input = st.text_input("Enter barcode or product name", 
                                            placeholder="e.g., 737628064502 or 'Coca Cola'",
                                            key="search_input")
            with col2:
                search_btn = st.button("Search", type="primary", use_container_width=True)
            
            if search_btn and search_input:
                with st.spinner("Searching..."):
                    if search_input.isdigit():
                        product = off_fetcher.fetch_product(search_input)
                        if product:
                            if not product.get('nutrients') or len(product.get('nutrients', {})) < 3:
                                usda_nutrients = usda_fetcher.fetch_nutrition(product.get('name', ''))
                                if usda_nutrients:
                                    product['nutrients'].update(usda_nutrients)
                            st.session_state.product = product
                            st.rerun()
                        else:
                            st.error("Product not found")
                    else:
                        results = off_fetcher.search_by_name(search_input)
                        if results:
                            st.success(f"Found {len(results)} products")
                            for idx, item in enumerate(results):
                                c1, c2, c3 = st.columns([1, 5, 1])
                                with c1:
                                    if item.get("image_url"): st.image(item["image_url"], width=60)
                                with c2:
                                    st.markdown(f"**{item.get('product_name', 'Unknown')}**")
                                    st.caption(f"{item.get('brands', 'Unknown')} • {item.get('code', 'N/A')}")
                                with c3:
                                    if st.button("Select", key=f"sel_{idx}"):
                                        product = off_fetcher.fetch_product(item.get('code', ''))
                                        if product:
                                            st.session_state.product = product
                                            st.rerun()
        
        # Display Product & News if available
        if st.session_state.product:
            product = st.session_state.product
            
            st.markdown("---")
            st.subheader(f"Results for: {product.get('name', 'Unknown Product')}")
            
            # Reuse logic to display product details (simplified version of UIRenderer from barcode.py)
            c1, c2 = st.columns([1, 2])
            with c1:
                if product.get("image"):
                    st.image(product["image"], width=200)
            with c2:
                st.markdown(f"**Brand:** {product.get('brand', 'Unknown')}")
                st.markdown(f"**Category:** {product.get('category', 'Unknown')}")
                
            # Health Score
            score = health_scorer.calculate_score(product.get('nutrients', {}))
            grade, color = health_scorer.get_grade(score)
            st.markdown(f"### Health Score: <span style='color:{color}'>{score} ({grade})</span>", unsafe_allow_html=True)
            
            # Additives
            additives = additive_analyzer.analyze(product.get('additives', []))
            if additives:
                st.markdown("### Additives Risk")
                high_risk = [a for a in additives if a['risk_level'] == 'High']
                if high_risk:
                    st.error(f"⚠️ {len(high_risk)} High Risk Additives Found")
                    for a in high_risk:
                        st.markdown(f"- **{a['name']} ({a['code']})**: {a['health_effects']}")
                else:
                    st.success("No high risk additives found.")
            
            # --- SAFETY NEWS INTEGRATION ---
            st.markdown("---")
            st.header("📰 Safety Alerts & News")
            
            product_name_for_news = product.get('name', '')
            # Try to get brand if name is generic
            if len(product_name_for_news) < 4 and product.get('brand'):
                product_name_for_news = product.get('brand')
            
            if product_name_for_news:
                with st.spinner(f"Searching safety news for {product_name_for_news}..."):
                    news_articles = fetch_product_news(product_name_for_news)
                
                if news_articles:
                    st.warning(f"Found {len(news_articles)} safety alerts/news items!")
                    for article in news_articles:
                        with st.expander(f"{article['title']} ({article['source']})"):
                            c_img, c_txt = st.columns([1, 3])
                            with c_img:
                                if article.get('thumbnail'):
                                    st.image(article['thumbnail'], use_column_width=True)
                            with c_txt:
                                st.markdown(f"**Date:** {format_date(article['date'])}")
                                st.markdown(f"[Read full article]({article['link']})")
                else:
                    st.info(f"No recent safety alerts found for '{product_name_for_news}'.")
            else:
                st.warning("Could not identify product name for news search.")
            
            # --- END SAFETY NEWS INTEGRATION ---

    def render_main_ui(self):
        """Render the main UI without st.set_page_config() call"""
        st.subheader("🥗 Smart Food Label Analyzer Pro")
        st.markdown("Decode your food's true nutritional story with AI")

        self.render_sidebar()

        # Create tabs for different sections
        tabs = st.tabs([
            "📸 Analyze Food",
            "🔍 Scan Product",
            "📊 Track Trends",
            "📚 Learn",
            "💬 Chat History",
            "📋 Reports"
        ])

        with tabs[0]:
            self.render_analysis_section()

        with tabs[1]:
            self.render_barcode_section()

        with tabs[2]:
            self.render_trends_section()

        with tabs[3]:
            self.render_education_section()

        with tabs[4]:
            self.render_chat_interface()

        with tabs[5]:
            self.render_report_section()

        # Footer with app information
        st.markdown("---")
        cols = st.columns([1, 1, 1])
        with cols[0]:
            st.markdown("**Smart Food Label Analyzer Pro** • v2.0")
        with cols[1]:
            st.markdown("Powered by Gemini AI")
        with cols[2]:
            st.markdown("© 2025 • [Privacy Policy](#)")

    def run(self):
        st.set_page_config(
            page_title="Smart Food Label Analyzer Pro",
            page_icon="🥗",
            layout="wide",
            initial_sidebar_state="expanded"
        )

        st.title("🥗 Smart Food Label Analyzer Pro")
        self.render_main_ui()


def run_label_analyzer():
    """Entry point for calling from main.py - no page config conflict"""
    app = FoodLabelAnalyzerApp()
    app.render_main_ui()


if __name__ == "__main__":
    app = FoodLabelAnalyzerApp()
    app.run()