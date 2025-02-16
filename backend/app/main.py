import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.endpoints.hello_world import router as hello_world_router
from app.db.session import DATA_DIR, SQLITE_URL, init_db
from app.endpoints.health import router as health_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="AppleHealthAnalytics API",
    description="Backend API for AppleHealthAnalytics",
    version="0.1.0",
)


# Middleware pour logger les requêtes
@app.middleware("http")
async def log_requests(request: Request, call_next):
    # logger.info(f"Incoming request: {request.method} {request.url}")
    # logger.info(f"Headers: {request.headers}")
    response = await call_next(request)
    # logger.info(f"Response status: {response.status_code}")
    return response

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Routes après le middleware
app.include_router(hello_world_router, prefix="/api/hello_world")
app.include_router(health_router, prefix="/api/health", tags=["health"])


# @app.on_event("startup")
# def startup_event():
#     logger.info(f"Using database at: {SQLITE_URL}")
#     logger.info(f"Current directory: {os.getcwd()}")
#     try:
#         os.makedirs(DATA_DIR, exist_ok=True)
#         logger.info(f"Directory contents of {DATA_DIR}: {os.listdir(DATA_DIR)}")
#     except Exception as e:
#         logger.error(f"Error accessing data directory: {str(e)}")
#     init_db()
#     logger.info("Database initialized")

@app.on_event("startup")
def startup_event():
    logger.info(f"Using database at: {SQLITE_URL}")
    logger.info(f"Current directory: {os.getcwd()}")
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        logger.info(f"Directory contents of {DATA_DIR}: {os.listdir(DATA_DIR)}")
    except Exception as e:
        logger.error(f"Error accessing data directory: {str(e)}")
    init_db()
    logger.info("Database initialized")