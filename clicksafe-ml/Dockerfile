# Build from the repository root:  docker build -f clicksafe-ml/Dockerfile -t clicksafe .
# Run:  docker run -p 8000:8000 -e DEMO_MODE=true clicksafe
FROM node:24-slim AS site
WORKDIR /site
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend .
RUN [ -f public/firebase-config.js ] || cp firebase-config.example.js public/firebase-config.js
RUN npm run build

FROM python:3.10-slim
WORKDIR /srv/clicksafe-ml
COPY clicksafe-ml/requirements.txt .
RUN pip install --no-cache-dir torch==2.1.0 --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt
COPY clicksafe-ml/app app
COPY clicksafe-ml/models models
COPY clicksafe-ml/data data
COPY --from=site /site/dist ../frontend/dist
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
