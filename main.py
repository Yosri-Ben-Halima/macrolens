"""Run the same-origin application after building apps/web."""

import uvicorn


def main():
    uvicorn.run("apps.api.app.main:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
