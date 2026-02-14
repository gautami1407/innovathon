# 🍽️ Food Safety & Health Analyzer

A comprehensive food product analysis tool that provides health insights, safety alerts, and nutritional information through barcode scanning and AI-powered analysis.

## Features

- 📸 **Food Label Analysis**: Upload food images for AI-powered nutritional analysis
- 🔍 **Barcode Scanner**: Scan product barcodes to fetch detailed product information
- 📰 **Safety Alerts**: Real-time safety news and recall information
- 🤖 **AI Analysis**: Powered by Google Gemini for intelligent insights
- 📊 **Nutritional Tracking**: Track and visualize your food consumption trends

## Deployment Options

### Option 1: Streamlit Community Cloud (Recommended)

1. Push your code to GitHub
2. Go to [share.streamlit.io](https://share.streamlit.io)
3. Connect your GitHub repository
4. Set main file path to `app.py`
5. Add secrets in the Streamlit dashboard:
   ```toml
   GEMINI_API_KEY = "your_key_here"
   USDA_API_KEY = "your_key_here"
   ```
6. Deploy!

### Option 2: Vercel (Experimental)

> **Note**: Vercel support for Streamlit is limited. Use Streamlit Community Cloud for best results.

1. Install Vercel CLI: `npm i -g vercel`
2. Run `vercel` in the project directory
3. Follow the prompts
4. Add environment variables in Vercel dashboard

### Option 3: Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Copy environment template
cp .env.example .env

# Edit .env with your API keys

# Run the app
streamlit run app.py
```

## Environment Variables

Create a `.env` file or add these to your deployment platform:

- `GEMINI_API_KEY`: Your Google Gemini API key
- `USDA_API_KEY`: Your USDA FoodData Central API key

## Project Structure

```
innovathon/
├── .streamlit/          # Streamlit configuration
│   └── config.toml
├── final_labelpadega_project/  # Original project files
│   └── project/
│       ├── pages/       # Streamlit pages
│       └── app.py       # Flask launcher (optional)
├── app.py              # Main Streamlit entry point
├── scanner.py          # Standalone scanner
├── requirements.txt    # Python dependencies
├── vercel.json        # Vercel configuration
└── .env.example       # Environment template
```

## Usage

1. **Analyze Food Labels**: Upload an image of a food label
2. **Scan Barcodes**: Use camera or enter barcode manually
3. **View Safety News**: Get real-time alerts for products
4. **Track Trends**: Monitor your nutritional intake over time

## Technologies

- **Frontend**: Streamlit
- **AI**: Google Gemini API
- **Data Sources**: OpenFoodFacts, USDA FoodData Central
- **News**: Google News RSS
- **Barcode**: OpenCV, streamlit-webrtc

## License

MIT License

## Support

For issues or questions, please open an issue on GitHub.
