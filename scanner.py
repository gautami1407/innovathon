import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="Food Scanner", layout="centered")
st.title("📦 Food Product Scanner")

html_code = """
<!DOCTYPE html>
<html>
<head>
<style>
body {
  font-family: Arial, sans-serif;
  text-align: center;
  background: #f4f6f8;
  margin: 0;
  padding: 10px;
}

h2 {
  margin-bottom: 15px;
}

.camera-box {
  width: 320px;
  height: 240px;
  margin: 0 auto 15px auto;
  border-radius: 12px;
  overflow: hidden;
  border: 3px solid #333;
  background: black;
}

video {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.buttons {
  margin: 15px;
}

button {
  padding: 12px 20px;
  font-size: 16px;
  border: none;
  background: #007bff;
  color: white;
  border-radius: 8px;
  cursor: pointer;
}

button:hover {
  background: #0056b3;
}

#result {
  margin-top: 20px;
  padding: 15px;
  background: white;
  border-radius: 10px;
  max-width: 320px;
  margin-left: auto;
  margin-right: auto;
  box-shadow: 0 4px 10px rgba(0,0,0,0.1);
  white-space: pre-wrap;
}
</style>
</head>
<body>

<h2>Food Product Scanner</h2>

<div class="camera-box">
  <video id="video" autoplay playsinline></video>
</div>

<div class="buttons">
  <button id="scanBtn">Scan Barcode</button>
</div>

<div id="result">Result will appear here...</div>

<script>
const video = document.getElementById("video");
const resultDiv = document.getElementById("result");
const scanBtn = document.getElementById("scanBtn");

let scanning = false;

// Start camera
async function startCamera() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: "environment" },
      audio: false
    });
    video.srcObject = stream;
  } catch (err) {
    resultDiv.innerText = "Camera access denied or not available.";
    console.error(err);
  }
}

startCamera();

// Fetch product data
async function fetchProduct(code) {
  try {
    const response = await fetch(
      `https://world.openfoodfacts.org/api/v0/product/${code}.json`
    );

    const data = await response.json();

    if (data.status === 1) {
      const product = data.product;

      resultDiv.innerHTML = `
        <h3>${product.product_name || "Unknown Product"}</h3>
        <p><b>Brand:</b> ${product.brands || "N/A"}</p>
        <p><b>Quantity:</b> ${product.quantity || "N/A"}</p>
        <p><b>NutriScore:</b> ${product.nutriscore_grade?.toUpperCase() || "N/A"}</p>
      `;
    } else {
      resultDiv.innerText = "Product not found.";
    }
  } catch (err) {
    console.error(err);
    resultDiv.innerText = "Error fetching product data.";
  }
}

// Continuous scan loop
async function scanLoop() {
  if (!("BarcodeDetector" in window)) {
    resultDiv.innerText = "Barcode not supported in this browser.";
    return;
  }

  const detector = new BarcodeDetector({
    formats: ["ean_13", "upc_a", "code_128"]
  });

  scanning = true;
  resultDiv.innerText = "Scanning...";

  while (scanning) {
    try {
      const barcodes = await detector.detect(video);

      if (barcodes.length > 0) {
        const code = barcodes[0].rawValue;
        scanning = false;

        resultDiv.innerText = "Barcode: " + code + "\\nFetching product...";
        await fetchProduct(code);
        return;
      }
    } catch (err) {
      console.error(err);
    }

    await new Promise(resolve => setTimeout(resolve, 300));
  }
}

scanBtn.addEventListener("click", () => {
  if (!scanning) {
    scanLoop();
  }
});
</script>

</body>
</html>
"""

components.html(html_code, height=650)
