from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from db import Base, engine
from routers import analyze
from routers import auth, aml, admin

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Rugpull Detector")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analyze.router)
app.include_router(auth.router)
app.include_router(aml.router)
app.include_router(admin.router)