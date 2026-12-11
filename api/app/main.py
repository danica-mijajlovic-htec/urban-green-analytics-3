from fastapi import FastAPI

app = FastAPI(title="Urban green API")


@app.get("/health")
def health():
    return {"status": "ok"}
