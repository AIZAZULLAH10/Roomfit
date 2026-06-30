from dotenv import load_dotenv

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.routes.analyze import router as analyze_router
from app.routes.marker import router as marker_router

# ==========================================
# Load Environment Variables
# ==========================================

load_dotenv()

# ==========================================
# Create Required Directories
# ==========================================

Path("app/uploads").mkdir(
    parents=True,
    exist_ok=True,
)

Path("app/processed").mkdir(
    parents=True,
    exist_ok=True,
)

Path("app/markers").mkdir(
    parents=True,
    exist_ok=True,
)

# ==========================================
# FastAPI App
# ==========================================

app = FastAPI(
    title="SmartRoomMatch API",
    version="1.0.0",
    description="Backend API for SmartRoomMatch AI Furniture Recommendation System",
)

# ==========================================
# CORS
# ==========================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # Change in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================
# Static Files
# ==========================================

app.mount(
    "/uploads",
    StaticFiles(directory="app/uploads"),
    name="uploads",
)

app.mount(
    "/processed",
    StaticFiles(directory="app/processed"),
    name="processed",
)

app.mount(
    "/markers",
    StaticFiles(directory="app/markers"),
    name="markers",
)

# ==========================================
# Routers
# ==========================================

app.include_router(analyze_router)
app.include_router(marker_router)

# ==========================================
# Startup
# ==========================================

@app.on_event("startup")
async def startup():

    print("=" * 60)
    print("🚀 SmartRoomMatch Backend Started")

    if os.getenv("GEMINI_API_KEY"):
        print("✅ Gemini API Key Loaded")
    else:
        print("⚠ GEMINI_API_KEY NOT FOUND")

    print("📂 Upload Folder   : app/uploads")
    print("📂 Processed Folder: app/processed")
    print("📂 Marker Folder   : app/markers")

    print("🌐 API Docs: http://127.0.0.1:8000/docs")
    print("=" * 60)

# ==========================================
# Root
# ==========================================

@app.get("/")
def root():

    return {
        "status": "success",
        "message": "SmartRoomMatch Backend Running",
        "docs": "http://127.0.0.1:8000/docs",
        "health": "http://127.0.0.1:8000/health",
    }

# ==========================================
# Health
# ==========================================

@app.get("/health")
def health():

    return {
        "status": "healthy",
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY")),
        "uploads_folder": True,
        "processed_folder": True,
        "markers_folder": True,
    }