FROM python:3.12-slim
# espeak-ng: offline fallback voice for every Indian language.
RUN apt-get update && apt-get install -y --no-install-recommends espeak-ng && rm -rf /var/lib/apt/lists/*
# Piper: natural female neural voices on CPU (Hindi, Telugu, Malayalam; Hindi also reads
# Marathi, Nepali and other Devanagari languages).
RUN pip install --no-cache-dir "piper-tts>=1.3,<2"
WORKDIR /app
RUN python - <<'EOF'
import os, urllib.request
base = "https://huggingface.co/rhasspy/piper-voices/resolve/main"
voices = ["hi/hi_IN/priyamvada/medium/hi_IN-priyamvada-medium",
          "te/te_IN/maya/medium/te_IN-maya-medium",
          "ml/ml_IN/meera/medium/ml_IN-meera-medium"]
os.makedirs("voices", exist_ok=True)
for v in voices:
    for ext in (".onnx", ".onnx.json"):
        urllib.request.urlretrieve(f"{base}/{v}{ext}?download=true", "voices/" + v.split("/")[-1] + ext)
EOF
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Tests that need no keys and no running server; the build fails if any breaks.
RUN python test_engine.py && python test_v2_fixes.py && python test_backend_api.py && python test_beneficiary.py \
    && python test_unified_assistant.py && python test_master_v2.py && rm -rf data
ENV PORT=8000 PYTHONUNBUFFERED=1 PIPER_VOICES=/app/voices
EXPOSE 8000
CMD ["python", "backend.py"]
