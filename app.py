import streamlit as st
import joblib
import numpy as np
import cv2
import torch
import torch.nn as nn
from pathlib import Path
from torchvision import models, transforms
from skimage.feature import hog
from PIL import Image

st.set_page_config(page_title="Screen Activity Focus Tracker", page_icon="🖥️", layout="centered")

@st.cache_resource
def load_assets():
    bundle_path = Path(__file__).resolve().parent / "screen_activity_focus_tracker.joblib"
    bundle = joblib.load(bundle_path)
    backbone = models.mobilenet_v3_small(weights="DEFAULT")
    backbone.classifier = nn.Identity()
    backbone.eval()
    preprocess = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    return bundle, backbone, preprocess

bundle, backbone, preprocess = load_assets()
pipeline = bundle["pipeline"]
selected_idx = bundle["selected_idx"]
class_names = bundle["class_names"]

def extract_features(pil_img):
    # 1. CNN embeddings (576)
    img_tensor = preprocess(pil_img.convert("RGB")).unsqueeze(0)
    with torch.no_grad():
        cnn_vec = backbone(img_tensor).numpy()  # (1, 576)

    # 2. Classical stats (9) & HOG (288)
    img_rgb = np.array(pil_img.convert("RGB"))
    img_small = cv2.resize(img_rgb, (128, 128))
    gray = cv2.cvtColor(img_small, cv2.COLOR_RGB2GRAY)

    mean_rgb = img_small.mean(axis=(0, 1))
    std_rgb = img_small.std(axis=(0, 1))
    brightness = gray.mean()
    contrast = gray.std()
    edges = cv2.Canny(gray, 100, 200)
    edge_density = np.mean(edges > 0)
    stats_vec = np.concatenate([mean_rgb, std_rgb, [brightness, contrast, edge_density]]).reshape(1, -1)

    gray_hog = cv2.resize(gray, (64, 64))
    hog_vec = hog(
        gray_hog, orientations=8, pixels_per_cell=(16, 16), cells_per_block=(2, 2), feature_vector=True
    ).reshape(1, -1)

    # 3. Engineered features (7)
    eps = 1e-6
    f_bright_contrast = brightness / (contrast + eps)
    f_color_var_mean = (std_rgb[0] + std_rgb[1] + std_rgb[2]) / 3.0
    f_warmth_index = mean_rgb[0] - mean_rgb[2]
    f_edge_x_contrast = edge_density * contrast
    f_cnn_energy = np.linalg.norm(cnn_vec, axis=1)[0]
    f_cnn_std = np.std(cnn_vec, axis=1)[0]
    f_hog_energy = np.sum(hog_vec ** 2, axis=1)[0]
    eng_vec = np.array([[
        f_bright_contrast, f_color_var_mean, f_warmth_index,
        f_edge_x_contrast, f_cnn_energy, f_cnn_std, f_hog_energy
    ]])

    # 4. Combine & select (187 + 7 = 194)
    all_vec = np.hstack([cnn_vec, hog_vec, stats_vec])
    selected_vec = all_vec[:, selected_idx]
    final_vec = np.hstack([selected_vec, eng_vec])
    return final_vec, brightness, contrast, edge_density

# --- UI ---
st.title("Screen Activity Focus Tracker")
st.write("Upload a screenshot to classify it as **Productive**, **Media**, or **Gaming** using a tuned **SVM (RBF)** model trained on 15,000 balanced screen images (**98.89% test accuracy**).")

uploaded_file = st.file_uploader("Upload a screen capture (JPG / PNG)", type=["jpg", "jpeg", "png"])

if uploaded_file is not None:
    try:
        image = Image.open(uploaded_file)
        image.load()
    except Exception as exc:
        st.error(f"Could not read the uploaded image: {exc}")
        st.stop()
    st.image(image, caption="Uploaded Screenshot", use_container_width=True)

    with st.spinner("Extracting features and classifying..."):
        feats, brightness, contrast, edge_density = extract_features(image)
        pred_id = pipeline.predict(feats)[0]
        probs = pipeline.predict_proba(feats)[0]
        pred_label = class_names[pred_id].upper()
        confidence = probs[pred_id] * 100

    st.success(f"### Prediction: **{pred_label}** ({confidence:.1f}% confidence)")

    st.subheader("Class Probabilities")
    st.bar_chart({name.capitalize(): float(probs[i]) for i, name in enumerate(class_names)})

    with st.expander("View Screen Image Statistics"):
        c1, c2, c3 = st.columns(3)
        c1.metric("Brightness", f"{brightness:.1f}")
        c2.metric("Contrast", f"{contrast:.1f}")
        c3.metric("Edge Density", f"{edge_density:.3f}")