FROM python:3.11-slim

WORKDIR /app

# 安装 Node.js（构建前端用）
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖文件
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install python-multipart aiofiles

# 复制前端源码并构建（构建产物在 /app/frontend/dist）
COPY frontend/ ./frontend/
RUN cd /app/frontend && npm install --legacy-peer-deps && npm run build

# 复制后端源码（包含 .env.example）
COPY backend/ .

# Zeabur 环境变量（API Key 在 Zeabur Dashboard 设置）
ENV PORT=8000
ENV HOST=0.0.0.0

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
