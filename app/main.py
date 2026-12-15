
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.characters import router as characters_router
from app.api.jobs import router as jobs_router
from app.api.pdf_stories import router as pdf_stories_router
from app.api.productions import router as productions_router
from app.api.stories import router as stories_router
from app.settings import Settings


STUDIO_DIR = Path(__file__).resolve().parent / "static" / "studio"

app = FastAPI(
    title="Kadhai Koodu Story Factory",
    version="1.0.0",
    description=(
        "AI-powered Tamil children's story "
        "content processing factory."
    ),
)

app.include_router(stories_router)
app.include_router(pdf_stories_router)
app.include_router(jobs_router)
app.include_router(productions_router)
app.include_router(characters_router)

if STUDIO_DIR.is_dir():
    app.mount(
        "/static/studio",
        StaticFiles(directory=str(STUDIO_DIR)),
        name="studio_static",
    )


@app.get("/")
def root_redirect():
    return RedirectResponse(url="/studio")


@app.get("/studio")
def studio_index():
    return FileResponse(str(STUDIO_DIR / "index.html"))


@app.get("/novaturient")
def novaturient_index():
    return FileResponse(str(STUDIO_DIR / "index.html"))


@app.get("/health")
def health():
    settings = Settings()
    return {
        "status": "ok",
        "service": "kadhai-koodu-story-factory",
        "image_provider": settings.image_provider,
        "cartoon_style_preset": settings.cartoon_style_preset,
        "animation_provider": settings.animation_provider,
    }
# app = FastAPI(
#     title="Kadhai Koodu Story Factory",
#     version="1.0.0",
#     description=(
#         "AI-powered Tamil children's story "
#         "content processing factory."
#     ),
# )


# app.include_router(
#     stories_router
# )


# @app.get("/health")
# def health():
#     return {
#         "status": "ok",
#         "service": "kadhai-koodu-story-factory",
#     }