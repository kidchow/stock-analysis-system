#!/bin/bash
# A股股票数据分析系统 - 一键启动脚本

cd "$(dirname "$0")"

# 加载环境变量
[ -f "$HOME/.zshrc" ] && source "$HOME/.zshrc"

echo "🚀 A股股票数据分析系统启动中..."

# 检查问财API Key
if [ -z "$IWENCAI_API_KEY" ]; then
  echo "⚠️  警告: IWENCAI_API_KEY 环境变量未设置，数据获取将无法工作"
fi

# 启动后端
echo "📡 启动后端服务 (端口 8000)..."
cd backend
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!
cd ..

# 启动前端
echo "🎨 启动前端服务 (端口 5173)..."
cd frontend
npm run dev &
FRONTEND_PID=$!
cd ..

echo ""
echo "✅ 系统已启动！"
echo ""
echo "📱 手机访问: http://<你的IP>:5173"
echo "💻 电脑访问: http://localhost:5173"
echo "📖 API文档:  http://localhost:8000/docs"
echo ""
echo "首次使用请在「设置」页面初始化股票数据"
echo ""
echo "按 Ctrl+C 停止所有服务"

# 捕获退出信号
trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; echo '👋 系统已关闭'; exit 0" SIGINT SIGTERM

# 等待
wait
