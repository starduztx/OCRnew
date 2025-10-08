import pytesseract
import os
import io
import base64
import json
import time
import uuid
from PIL import Image, Image as PILImage 
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import numpy as np 
import cv2
import requests
import shutil

<<<<<<< HEAD
# 🔹 ตั้งค่า Tesseract path ให้หา binary จาก virtualenv หรือ PATH
tesseract_path = shutil.which("tesseract")
if tesseract_path:
    pytesseract.pytesseract.tesseract_cmd = tesseract_path

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
=======

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise ValueError("No GEMINI_API_KEY set for Flask application")
GEMINI_MODEL_NAME = "gemini-2.5-flash-preview-05-20"
API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL_NAME}:generateContent?key={GEMINI_API_KEY}"
>>>>>>> friend/main
GEMINI_MODEL_NAME = "gemini-2.5-flash-preview-05-20"
API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL_NAME}:generateContent?key={GEMINI_API_KEY}"

app = Flask(__name__, static_folder='../frontend')
CORS(app)

UPLOAD_FOLDER = 'uploads'
RESULTS_FOLDER = 'results'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['RESULTS_FOLDER'] = RESULTS_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(RESULTS_FOLDER, exist_ok=True)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- OCR Function ---
def run_ocr(image_path, lang):
    if lang == 'eng':
        custom_config = r'--oem 1 --psm 3 -c tessedit_char_whitelist=abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,!@#$%^&*()-_+=/'
    elif lang == 'tha':
        custom_config = r'--oem 1 --psm 1'
    else:
        custom_config = r'--oem 1 --psm 3'
        
    try:
        img = PILImage.open(image_path)
        text = pytesseract.image_to_string(img, lang=lang, config=custom_config)
        return text
    except pytesseract.TesseractError as e:
        return f"Tesseract Error: {e}"
    except Exception as e:
        return f"General OCR Error: {e}"

# --- AI Analysis Function ---
def analyze_ocr_text(ocr_text):
    system_prompt = (
        "You are an expert document analysis system. Extract key info from OCR text into JSON. "
        "Do not translate content. 'sectionTitle' matches content language."
    )

    user_query = (
        "Analyze this OCR text and extract key info as JSON.\n\n---\n\n" + ocr_text
    )

    response_schema = {
        "type": "OBJECT",
        "properties": {
            "sections": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "sectionTitle": {"type": "STRING"},
                        "content": {"type": "STRING"}
                    },
                    "required": ["sectionTitle", "content"]
                }
            }
        },
        "required": ["sections"]
    }

    payload = {
        "contents": [{"parts": [{"text": user_query}]}],
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "generationConfig": { 
            "responseMimeType": "application/json",
            "responseSchema": response_schema
        }
    }

    max_retries = 3
    delay = 1

    for attempt in range(max_retries):
        try:
            response = requests.post(API_URL, headers={'Content-Type': 'application/json'}, json=payload)
            response.raise_for_status()
            result = response.json()
            json_string = result.get('candidates', [{}])[0].get('content', {}).get('parts', [{}])[0].get('text', '{}')

            if json_string.startswith("```json"):
                json_string = json_string.split('\n', 1)[-1]
            if json_string.endswith("```"):
                json_string = json_string[:-3]
            
            data = json.loads(json_string)
            return data.get("sections", [])

        except requests.exceptions.HTTPError as e:
            if e.response.status_code in [429, 500, 503] and attempt < max_retries - 1:
                time.sleep(delay)
                delay *= 2
                continue
            else:
                return {"error": f"HTTP Error: {e.response.status_code}", "message": e.response.text}
        except Exception as e:
            if attempt < max_retries - 1:
                time.sleep(delay)
                delay *= 2
                continue
            else:
                return {"error": "AI Processing Failed", "message": str(e)}

    return {"error": "AI Processing Failed", "message": "Multiple retries failed."}

# --- Image Preprocess ---
def preprocess_and_crop(image_path):
    n = np.fromfile(image_path, np.uint8)
    img_cv = cv2.imdecode(n, cv2.IMREAD_COLOR)
    if img_cv is None:
        raise ValueError("Cannot decode image.")

    original_h, original_w, _ = img_cv.shape
    gray = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)
    blurred = cv2.medianBlur(gray, 5)
    thresh = cv2.adaptiveThreshold(blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 11, 2)

    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    largest_contour = None
    max_area = 0
    min_area_threshold = original_h * original_w * 0.10

    for c in contours:
        area = cv2.contourArea(c)
        if area > max_area and area > min_area_threshold:
            max_area = area
            largest_contour = c

    cropped_img_cv = img_cv
    if largest_contour is not None:
        x, y, w, h = cv2.boundingRect(largest_contour)
        padding = 20
        x = max(0, x - padding)
        y = max(0, y - padding)
        x_end = min(original_w, x + w + 2 * padding)
        y_end = min(original_h, y + h + 2 * padding)
        cropped_img_cv = img_cv[y:y_end, x:x_end]

    gray_for_ocr = cv2.cvtColor(cropped_img_cv, cv2.COLOR_BGR2GRAY)
    blurred_for_ocr = cv2.medianBlur(gray_for_ocr, 3)
    processed_for_ocr_cv = cv2.adaptiveThreshold(blurred_for_ocr, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 21, 5)

    return cropped_img_cv, processed_for_ocr_cv

# --- Analysis Pipeline ---
def run_analysis_pipeline(ocr_text):
    if "Tesseract Error" in ocr_text:
        return {'final_status': 'ocr_failed', 'message': ocr_text, 'ai_sections': []}
    elif not ocr_text.strip():
        return {'final_status': 'ocr_empty', 'message': 'OCR found no text', 'ai_sections': []}
    else:
        sections = analyze_ocr_text(ocr_text)
        if isinstance(sections, dict) and "error" in sections:
            return {'final_status': 'ai_failed', 'message': sections['message'], 'ai_sections': []}
        return {'final_status': 'success', 'message': 'Processing complete', 'ai_sections': sections}

# --- Flask Routes ---
@app.route('/api/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'status': 'error', 'message': 'No file part'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'status': 'error', 'message': 'No selected file'}), 400
    if file and allowed_file(file.filename):
        try:
            _, ext = os.path.splitext(file.filename)
            safe_name = str(uuid.uuid4()) + ext.lower()
            original_path = os.path.join(app.config['UPLOAD_FOLDER'], safe_name)
            file.save(original_path)

            cropped_cv, processed_cv = preprocess_and_crop(original_path)
            cropped_visual = Image.fromarray(cv2.cvtColor(cropped_cv, cv2.COLOR_BGR2RGB))
            cropped_ocr = Image.fromarray(processed_cv)

            cropped_filename = "cropped_" + safe_name
            cropped_path = os.path.join(app.config['RESULTS_FOLDER'], cropped_filename)
            cropped_visual.save(cropped_path)

            ocr_temp_path = os.path.join(app.config['RESULTS_FOLDER'], "ocr_temp_" + safe_name)
            cropped_ocr.save(ocr_temp_path)

            ocr_lang = 'tha+eng'
            fname_lower = file.filename.lower()
            if 'eng' in fname_lower:
                ocr_lang = 'eng'
            elif 'ไทย' in fname_lower or 'tha' in fname_lower:
                ocr_lang = 'tha'

            ocr_text = run_ocr(ocr_temp_path, lang=ocr_lang)

            os.remove(ocr_temp_path)
            os.remove(original_path)

            results = run_analysis_pipeline(ocr_text)

            return jsonify({
                'status': results['final_status'],
                'message': results['message'],
                'ocr_text': ocr_text,
                'cropped_image': f'api/results/{cropped_filename}',
                'sections': results['ai_sections']
            }), 200

        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500

    return jsonify({'status': 'error', 'message': 'Invalid file type'}), 400

@app.route('/api/results/<filename>')
def serve_processed_file(filename):
    return send_from_directory(app.config['RESULTS_FOLDER'], filename)

@app.route('/')
def serve_frontend():
    return send_from_directory(app.static_folder, 'index.html')

# --- Main ---
if __name__ == '__main__':
<<<<<<< HEAD
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
=======
    app.run(debug=True, use_reloader=False)
>>>>>>> friend/main
