from datetime import datetime
from typing import List, Optional, Any

from fastapi import FastAPI, HTTPException, Query, Path, Request
from pydantic import BaseModel, Field, validator

from fastapi.responses import JSONResponse
from fastapi.exception_handlers import http_exception_handler
from fastapi import HTTPException as FastAPIHTTPException

app = FastAPI(title="Flight Manager API")

flights_db = [
    {"id": 1, "flight_number": "VN-213", "destination": "Da Nang", "available_seats": 45, "status": "scheduled"},
    {"id": 2, "flight_number": "VJ-122", "destination": "Phu Quoc", "available_seats": 12, "status": "scheduled"},
]

class Flight(BaseModel):
    id: int
    flight_number: str
    destination: str
    available_seats: int
    status: str

class FlightCreate(BaseModel):
    flight_number: str = Field(..., min_length=5, max_length=10)
    destination: str = Field(..., min_length=1)
    available_seats: int = Field(..., ge=1)

    @validator("flight_number")
    def strip_flight_number(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Flight number must not be empty or blank.")
        return v

    @validator("destination")
    def strip_destination(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Destination must not be empty or blank.")
        return v


class UnifiedResponse(BaseModel):
    statusCode: int
    message: str
    data: Optional[Any]
    error: Optional[str]
    path: str

def get_next_id() -> int:
    if not flights_db:
        return 1
    return max(f["id"] for f in flights_db) + 1


def find_flight_by_id(flight_id: int) -> Optional[dict]:
    for f in flights_db:
        if f["id"] == flight_id:
            return f
    return None


def flight_number_exists(flight_number: str) -> bool:
    for f in flights_db:
        if f["flight_number"] == flight_number:
            return True
    return False

@app.get("/flights", response_model=UnifiedResponse)
async def get_flights(
    request: Request,
    status: Optional[str] = Query(default=None, description="Filter flights by status"),
):
    path = request.url.path

    if status:
        filtered = [f for f in flights_db if f.get("status") == status]
    else:
        filtered = flights_db

    return UnifiedResponse(
        statusCode=200,
        message="Lấy danh sách chuyến bay thành công!",
        data=filtered,
        error=None,
        path=path,
    )


@app.post("/flights", response_model=UnifiedResponse, status_code=201)
async def create_flight(request: Request, payload: FlightCreate):
    path = request.url.path

    if flight_number_exists(payload.flight_number):
        raise HTTPException(
            status_code=400,
            detail={
                "statusCode": 400,
                "message": "Lỗi: Số hiệu chuyến bay này đã tồn tại trên hệ thống điều hành!",
                "data": None,
                "error": "ERR-AIR-01: Flight number conflict in current active schedule database.",
                "path": path,
            },
        )

    new_id = get_next_id()
    created_at = datetime.utcnow().isoformat()

    new_flight = {
        "id": new_id,
        "flight_number": payload.flight_number,
        "destination": payload.destination,
        "available_seats": payload.available_seats,
        "status": "scheduled",
        "created_at": created_at, 
    }

    flights_db.append(new_flight)

    response_data = {
        "id": new_flight["id"],
        "flight_number": new_flight["flight_number"],
        "destination": new_flight["destination"],
        "available_seats": new_flight["available_seats"],
        "status": new_flight["status"],
    }

    return UnifiedResponse(
        statusCode=201,
        message="Khởi tạo chuyến bay mới thành công!",
        data=response_data,
        error=None,
        path=path,
    )


@app.delete("/flights/{flight_id}", response_model=UnifiedResponse)
async def delete_flight(
    request: Request,
    flight_id: int = Path(..., description="ID of the flight to delete"),
):
    path = request.url.path

    target = find_flight_by_id(flight_id)
    if not target:
        raise HTTPException(
            status_code=404,
            detail={
                "statusCode": 404,
                "message": "Lỗi: Không tìm thấy mã chuyến bay yêu cầu để hủy!",
                "data": None,
                "error": "ERR-AIR-02: Target flight ID is missing from system scope.",
                "path": path,
            },
        )

    flights_db.remove(target)

    return UnifiedResponse(
        statusCode=200,
        message="Hủy chuyến bay thành công!",
        data=None,
        error=None,
        path=path,
    )

@app.exception_handler(FastAPIHTTPException)
async def unified_http_exception_handler(request: Request, exc: FastAPIHTTPException):
   
    if isinstance(exc.detail, dict) and {
        "statusCode",
        "message",
        "data",
        "error",
        "path",
    }.issubset(exc.detail.keys()):
        return JSONResponse(status_code=exc.status_code, content=exc.detail)

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "statusCode": exc.status_code,
            "message": "HTTP error occurred.",
            "data": None,
            "error": str(exc.detail),
            "path": request.url.path,
        },
    )