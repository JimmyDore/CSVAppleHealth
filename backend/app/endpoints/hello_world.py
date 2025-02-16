from fastapi import APIRouter

router = APIRouter()

@router.get("/hello")
async def hello_world():
    """Simple hello world endpoint"""
    return {"message": "Hello, World!"}
