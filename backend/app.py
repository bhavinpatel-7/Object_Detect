"""
Upload image and detect objects via Roboflow serverless workflow.
Same API as inference_sdk run_workflow (HTTP fallback for Python 3.13).
"""
import os
import base64
import io
import time
import requests
from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
CORS(app)

ROBOFLOW_API_KEY = os.getenv("ROBOFLOW_API_KEY", "9GaIcLlX2trn1tYEtoXv")
ROBOFLOW_WORKFLOW_WORKSPACE = os.getenv("ROBOFLOW_WORKFLOW_WORKSPACE", "bhavins-workspace-gvflo")
ROBOFLOW_WORKFLOW_ID = os.getenv(
    "ROBOFLOW_WORKFLOW_ID",
    "find-fire-alarms-user-info-displays-front-cameras-speakers-and-rear-cameras",
)
MAX_IMAGE_DIMENSION = int(os.getenv("MAX_IMAGE_DIMENSION", "1280"))
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.25"))


def _resize_image_if_needed(image_bytes: bytes, max_dim: int):
    """Resize if needed; return (image_bytes, width, height) of image sent to model."""
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        w, h = img.size
        if w <= max_dim and h <= max_dim:
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=85)
            return out.getvalue(), w, h
        if w > h:
            new_w, new_h = max_dim, int(h * max_dim / w)
        else:
            new_w, new_h = int(w * max_dim / h), max_dim
        img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=85)
        return out.getvalue(), new_w, new_h
    except Exception:
        from PIL import Image
        img = Image.open(io.BytesIO(image_bytes))
        return image_bytes, img.width, img.height


def run_workflow_on_image(image_base64: str) -> dict:
    """Call serverless workflow (same as inference_sdk run_workflow)."""
    base = "https://serverless.roboflow.com"
    url = f"{base.rstrip('/')}/{ROBOFLOW_WORKFLOW_WORKSPACE}/workflows/{ROBOFLOW_WORKFLOW_ID}"
    payload = {
        "api_key": ROBOFLOW_API_KEY,
        "inputs": {"image": {"type": "base64", "value": image_base64}},
        "use_cache": True,
    }
    resp = requests.post(
        url,
        json=payload,
        timeout=60,
        proxies={"http": None, "https": None},
    )
    resp.raise_for_status()
    return resp.json()


def _is_prediction_like(d: dict) -> bool:
    """True if dict looks like an object detection prediction (bbox + class/confidence)."""
    if not isinstance(d, dict):
        return False
    has_bbox = (
        ("x" in d and "y" in d and ("width" in d or "height" in d)) or
        ("x_min" in d and "y_min" in d and ("x_max" in d or "y_max" in d)) or
        ("left" in d and "top" in d and ("width" in d or "height" in d))
    )
    has_class = "class" in d or "class_name" in d or "class_id" in d
    has_conf = "confidence" in d
    return (has_bbox and (has_class or has_conf)) or (has_class and has_conf and ("x" in d or "x_min" in d))


def _norm_prediction(p: dict) -> dict:
    """Normalise one prediction to center x,y + width, height + class, confidence."""
    x = p.get("x", 0)
    y = p.get("y", 0)
    w = p.get("width", 0)
    h = p.get("height", 0)
    # Handle xyxy (x_min, y_min, x_max, y_max) format
    if "x_min" in p or "x_max" in p:
        x_min = p.get("x_min", 0)
        y_min = p.get("y_min", 0)
        x_max = p.get("x_max", 0)
        y_max = p.get("y_max", 0)
        w = x_max - x_min
        h = y_max - y_min
        x = x_min + w / 2
        y = y_min + h / 2
    return {
        "class": p.get("class") or p.get("class_name") or str(p.get("class_id", "unknown")),
        "class_id": int(p.get("class_id", -1)),
        "confidence": float(p.get("confidence", 0)),
        "x": float(x),
        "y": float(y),
        "width": float(w),
        "height": float(h),
    }


def _collect_predictions(value, out: list) -> None:
    """Recursively collect prediction-like dicts from value (list, dict, or nested)."""
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict) and _is_prediction_like(item):
                try:
                    out.append(_norm_prediction(item))
                except (TypeError, ValueError):
                    pass
            elif isinstance(item, (dict, list)):
                _collect_predictions(item, out)
    elif isinstance(value, dict):
        if _is_prediction_like(value):
            try:
                out.append(_norm_prediction(value))
            except (TypeError, ValueError):
                pass
        for v in value.values():
            _collect_predictions(v, out)


def _workflow_outputs_to_predictions(result: dict) -> tuple:
    """Extract all predictions from workflow response (any structure)."""
    predictions = []
    img_w, img_h = None, None

    if result.get("image") and isinstance(result["image"], dict):
        img_w = result["image"].get("width")
        img_h = result["image"].get("height")

    # 1) Top-level "predictions"
    top = result.get("predictions")
    if isinstance(top, list):
        _collect_predictions(top, predictions)

    # 2) "outputs" array or dict (workflow)
    outputs = result.get("outputs")
    if isinstance(outputs, list):
        for out in outputs:
            if isinstance(out, dict):
                for v in out.values():
                    _collect_predictions(v, predictions)
                for k, v in out.items():
                    if "image" in (k or "").lower() and isinstance(v, dict):
                        img_w = img_w or v.get("width")
                        img_h = img_h or v.get("height")
    elif isinstance(outputs, dict):
        _collect_predictions(outputs, predictions)

    # 3) Recursively scan entire response for prediction-like objects
    if not predictions:
        _collect_predictions(result, predictions)

    # Keep only detections above confidence threshold
    predictions = [p for p in predictions if p["confidence"] >= CONFIDENCE_THRESHOLD]
    return predictions, img_w, img_h


@app.route("/")
def index():
    return jsonify({"status": "ok", "message": "Upload image to /detect to run workflow."})


@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "api_key_set": bool(ROBOFLOW_API_KEY),
        "workflow": ROBOFLOW_WORKFLOW_ID,
        "workspace": ROBOFLOW_WORKFLOW_WORKSPACE,
    })


@app.route("/detect", methods=["POST"])
def detect():
    if "image" not in request.files:
        return jsonify({"error": "No image file"}), 400
    file = request.files["image"]
    if not file.filename:
        return jsonify({"error": "No image file"}), 400

    start = time.time()
    try:
        image_bytes = file.read()
        image_bytes, inference_w, inference_h = _resize_image_if_needed(image_bytes, MAX_IMAGE_DIMENSION)
        image_b64 = base64.b64encode(image_bytes).decode("utf-8")

        result = run_workflow_on_image(image_b64)
        predictions, out_w, out_h = _workflow_outputs_to_predictions(result)
        elapsed = int((time.time() - start) * 1000)

        # Use inference dimensions so frontend scales boxes correctly (predictions are in this space)
        img_w = out_w if out_w and out_h else inference_w
        img_h = out_h if out_w and out_h else inference_h

        payload = {
            "success": True,
            "count": len(predictions),
            "predictions": predictions,
            "time_ms": elapsed,
            "image_width": img_w,
            "image_height": img_h,
            "model": ROBOFLOW_WORKFLOW_ID,
        }
        # ?debug=1 returns raw workflow response to fix parsing
        if request.args.get("debug"):
            payload["_raw_workflow_response"] = result
        return jsonify(payload)
    except requests.HTTPError as e:
        msg = "Roboflow error. Try a smaller image or try again later." if e.response.status_code == 502 else str(e)
        return jsonify({"error": msg}), e.response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    print(f"Backend http://localhost:{port}  workflow={ROBOFLOW_WORKFLOW_ID}")
    app.run(debug=True, host="0.0.0.0", port=port)
