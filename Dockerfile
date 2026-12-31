FROM node:24-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 APP_ENV=production
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/app backend/app
COPY backend/assets backend/assets
COPY backend/scripts backend/scripts
COPY --from=web /web/dist frontend/dist
RUN useradd --create-home app && mkdir backend/data && chown app backend/data
USER app
EXPOSE 8000
# 로그인 상태를 서버 파일 하나에 두므로 프로세스는 하나만 켠다(여러 대로 늘릴 때는 공용 저장소로 바꿔야 한다).
CMD ["sh", "-c", "uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips \"${TRUSTED_PROXY:-127.0.0.1}\""]
