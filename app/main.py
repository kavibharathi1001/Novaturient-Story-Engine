
from fastapi import FastAPI

from app.api.stories import router as stories_router
from app.api.pdf_stories import router as pdf_stories_router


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


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "kadhai-koodu-story-factory",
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