"""FastAPI 应用入口"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.routes import parse


# 创建 FastAPI 应用
app = FastAPI(
    title=settings.API_TITLE,
    version=settings.API_VERSION,
    description="日文新闻聚合解析 API",
)

# 添加 CORS 中间件（必须在其他中间件之前）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["*"],
    max_age=3600,
)

# 注册路由
app.include_router(parse.router)


# 为所有 API 路由添加 OPTIONS 支持
@app.options("/{full_path:path}")
async def preflight_handler(full_path: str):
    return {"message": "OK"}


@app.get("/")
async def root():
    """根路径"""
    return {
        "message": "欢迎使用日文新闻解析 API",
        "version": settings.API_VERSION,
        "docs": "/docs",
        "redoc": "/redoc",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
