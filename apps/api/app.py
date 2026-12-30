"""Vercel's Python runtime looks here for `app`. Everywhere else runs `f1_api.main:create_app`."""

from f1_api.main import create_app

app = create_app()
