FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=7860

RUN pip install --no-cache-dir \
    "Flask>=3.1,<4" \
    "gunicorn>=21.2" \
    "joblib==1.6.0" \
    "numpy==2.5.5" \
    "scipy==1.18.1" \
    "scikit-learn==1.9.1"

COPY app.py feature_extraction.py models.py predict.py model.joblib ./
COPY reports/latest_evaluation.json ./reports/latest_evaluation.json
COPY templates ./templates
COPY static ./static

# Build-time standalone offline verification before serving
RUN python predict.py "https://dichvucong.gov.vn/p/home/dvc-trang-chu.html" "http://v1etcombank-login.xyz/xacminh"

EXPOSE 7860

CMD ["gunicorn", "--bind", "0.0.0.0:7860", "--workers", "2", "--threads", "2", "app:app"]
