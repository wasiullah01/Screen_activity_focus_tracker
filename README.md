# Screen Activity Focus Tracker

An interactive Streamlit application that classifies an uploaded screenshot into:

- **Productive**
- **Media**
- **Gaming**

The app combines deep CNN embeddings with classical image features and uses a tuned RBF-support vector machine (SVM) pipeline to produce a class prediction and probability chart.

![Screen Activity Focus Tracker](localhost_8501_.png)

## Features

- Upload JPG, JPEG, or PNG screenshots
- Predict the screen activity category
- Display confidence and class probabilities
- View brightness, contrast, and edge-density statistics
- Use a cached MobileNetV3-Small feature extractor

## Model Overview

The classification pipeline extracts a 194-feature vector for each image:

| Feature group | Dimensions |
|---|---:|
| MobileNetV3-Small CNN embeddings | 576 |
| HOG descriptors | 288 |
| RGB, grayscale, and edge statistics | 9 |
| Engineered CNN/HOG/statistical features | 7 |
| Selected base features | 187 |
| Final feature vector | 194 |

The pretrained model bundle contains:

- The tuned scikit-learn pipeline
- Selected feature indices
- Class names
- Model metadata

The application reports a test accuracy of **98.89%** in the UI. The image below demonstrates one productive-screen classification.

## Project Structure

```text
screen_activity_focus_tracker/
|-- app.py
|-- requirements.txt
|-- screen_activity_focus_tracker.joblib
|-- screenanalysis.ipynb
|-- localhost_8501_.png
|-- README.md
```

## Requirements

- Python 3.11
- Windows, macOS, or Linux
- Internet access during the first run to download the MobileNetV3-Small pretrained weights

Python 3.11 is recommended because the dependency set is not compatible with Python 3.15.

## Installation

Clone or download the project, open a terminal in the project directory, and create a virtual environment.

### Windows

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### macOS or Linux

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Run the Application

```bash
streamlit run app.py
```

Streamlit will print a local URL, usually:

```text
http://localhost:8501
```

You can upload a screenshot through the file uploader and view the resulting prediction.

## How It Works

1. The app loads the serialized model bundle and pretrained MobileNetV3-Small weights.
2. The uploaded image is converted to RGB and resized for CNN processing.
3. The app extracts:
   - A 576-value CNN embedding
   - A 288-value HOG descriptor
   - Nine RGB, grayscale, brightness, contrast, and edge statistics
   - Seven additional engineered features
4. The selected feature subset and engineered features are combined into a 194-value vector.
5. The RBF-SVM pipeline predicts the class and class probabilities.

## Troubleshooting

### Streamlit or dependencies will not install

Confirm that Python 3.11 is active:

```bash
python --version
```

Then reinstall the dependencies in a clean virtual environment.

### The model bundle is not found

Run the app from the project directory and confirm that `screen_activity_focus_tracker.joblib` is present beside `app.py`.

### MobileNet weights cannot be downloaded

The pretrained weights are downloaded to the local TorchHub cache on the first run. Allow network access to `download.pytorch.org`, then restart the app.
